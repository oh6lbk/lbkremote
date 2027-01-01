"""Oma suojattu verkko Tailscalen sijasta, esim. ZeroTier tai WireGuard: sivu myös asetuksen `listen` osoitteessa.

Yhteys puretaan tässä ja välitetään ohjelman omaan porttiin 127.0.0.1:ssä, joten kaikki muu toimii samoin kuin
Tailscalen kautta. Vika täällä ei pysäytä ohjelmaa."""
import asyncio
import ipaddress
import logging
import os
import pathlib
import socket
import ssl

log = logging.getLogger('verkko')
MAX = 64            # yhteyksiä yhtä aikaa


def address(text):
    """Osoite, jos se kelpaa. Julkinen osoite ja "kaikki osoitteet" eivät kelpaa: sivu ei saa näkyä internetiin."""
    try:
        ip = ipaddress.ip_address(text.strip())
    except ValueError:
        return None
    bad = ip.is_global or ip.is_unspecified or ip.is_loopback or ip.is_multicast or ip.is_link_local or ip.is_reserved
    return None if bad else str(ip)


def url(ip, port):
    return 'https://%s:%d' % ('[%s]' % ip if ':' in ip else ip, port)


async def own_cert(home, ip):
    """Itse tehty varmenne; sama säilyy, kunnes osoite vaihtuu."""
    name = 'oma-' + ip.replace(':', '_')
    cert, key = home / (name + '.crt'), home / (name + '.key')
    if not cert.exists() or not key.exists():
        home.mkdir(parents=True, exist_ok=True)
        old = os.umask(0o077)
        try:
            p = await asyncio.create_subprocess_exec(
                'openssl', 'req', '-x509', '-newkey', 'ec', '-pkeyopt', 'ec_paramgen_curve:prime256v1', '-nodes', '-days', '3650',
                '-subj', '/CN=LBKREMOTE', '-addext', 'subjectAltName=IP:' + ip, '-keyout', str(key) + '.tmp', '-out', str(cert) + '.tmp',
                stdin=asyncio.subprocess.DEVNULL, stdout=asyncio.subprocess.DEVNULL, stderr=asyncio.subprocess.PIPE)
        finally:
            os.umask(old)
        _, err = await p.communicate()
        if p.returncode:
            raise OSError('openssl: ' + err.decode(errors='replace')[-200:])
        os.replace(str(key) + '.tmp', key)
        os.replace(str(cert) + '.tmp', cert)
    return cert, key


async def _pipe(r, w):
    try:
        while data := await r.read(65536):
            w.write(data)
            await w.drain()
    except (OSError, ssl.SSLError):
        pass
    finally:
        w.close()


async def run(s, home, target, wait=10):
    """Avaa osoitteen heti, kun verkko on ylhäällä; yrittää uudelleen niin kauan kuin ohjelma on käynnissä."""
    if not s['listen']:
        return
    ip = address(s['listen'])
    try:
        port = int(s['listen_port'])
    except ValueError:
        port = 0
    if not ip or not 1024 <= port < 65536:
        log.error('asetukset.ini: listen tai listen_port ei kelpaa. Anna tämän laitteen osoite omassa suojatussa verkossa, ei julkista osoitetta')
        return
    live, said = set(), None

    async def one(r, w):
        if len(live) >= MAX:
            w.close()
            return
        live.add(w)
        try:
            r2, w2 = await asyncio.open_connection('127.0.0.1', target)
            await asyncio.gather(_pipe(r, w2), _pipe(r2, w))
        except OSError:
            pass
        finally:
            live.discard(w)
            w.close()

    stamp = lambda: [os.stat(f).st_mtime for f in (cert, key)]
    while True:
        try:
            if s['cert'] and s['cert_key']:
                cert, key = (pathlib.Path(os.path.expanduser(s[k])) for k in ('cert', 'cert_key'))
            else:
                cert, key = await own_cert(home, ip)
            ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
            ctx.load_cert_chain(cert, key)
            seen = stamp()
            sock = socket.create_server((ip, port), family=socket.AF_INET6 if ':' in ip else socket.AF_INET)
            async with await asyncio.start_server(one, sock=sock, ssl=ctx, ssl_handshake_timeout=10):
                log.info('oma verkko on auki: %s', url(ip, port))
                said = None
                try:
                    while True:
                        await asyncio.sleep(60)
                        try:
                            if stamp() != seen:             # uusittu varmenne käyttöön ilman uudelleenkäynnistystä
                                ctx.load_cert_chain(cert, key)
                                seen = stamp()
                        except (OSError, ssl.SSLError) as e:
                            log.warning('varmenne: %s', e)
                finally:
                    for w in list(live):
                        w.close()
        except (OSError, ssl.SSLError) as e:
            if str(e) != said:
                said = str(e)
                log.warning('oma verkko ei aukea vielä, yritetään uudelleen: %s', e)
            await asyncio.sleep(wait)
