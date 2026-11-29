#!/usr/bin/env python3
"""Exporta o relatório Markdown para PDF com os arquivos da demonstração anexos."""
import base64
import json
import os
from pathlib import Path
import signal
import socket
import subprocess
import tempfile
import time
from zipfile import ZIP_DEFLATED, ZipFile

ROOT = Path(__file__).resolve().parents[2]
SOURCE = ROOT/'logs/relatorio/relatorio.md'
OUTPUT = ROOT/'docs/relatorio.pdf'


def attach_artifacts(pdf, directory):
    scripts = directory/'scripts-cardeal.zip'
    public_files = [
        'lab.sh', 'VERSION', 'requirements.txt', 'config/lab.env.example',
        'config/debian-image.json', 'config/email-demo.json', 'topologia/topologia.dot',
    ]
    with ZipFile(scripts, 'w', compression=ZIP_DEFLATED) as archive:
        for name in public_files:
            archive.write(ROOT/name, name)
        for folder, extensions in (
            ('src', {'.sh', '.py', '.lua'}),
            ('templates', {'.in', '.css'}),
            ('config/packages', {'.txt'}),
        ):
            for path in sorted((ROOT/folder).rglob('*')):
                if path.is_file() and path.suffix in extensions:
                    archive.write(path, path.relative_to(ROOT))

    attachments = [ROOT/'wireshark'/f'{name}.pcapng' for name in ('dhcp', 'dns', 'http', 'email')]
    attachments += [ROOT/'topologia/topologia.svg', scripts]
    for index, attachment in enumerate(attachments):
        result = directory/f'com-anexos-{index}.pdf'
        subprocess.run(['pdfattach', pdf, attachment, result], check=True)
        pdf = result
    return pdf


def main():
    OUTPUT.parent.mkdir(exist_ok=True)
    temporary = ROOT/'tmp'
    temporary.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='firefox-relatorio-', dir=temporary) as directory:
        work = Path(directory)
        html = work/'relatorio.html'
        subprocess.run(['pandoc', SOURCE, '--standalone', '--embed-resources',
                        '--metadata', 'lang=pt-BR', '--metadata', 'pagetitle=Projeto de Infraestrutura de uma Empresa',
                        '--css', ROOT/'templates/relatorio/estilo.css', '-o', html],
                       cwd=SOURCE.parent, check=True)
        profile = work/'perfil'
        profile.mkdir()
        with socket.socket() as probe:
            probe.bind(('127.0.0.1', 0))
            port = probe.getsockname()[1]
        (profile/'user.js').write_text(f'user_pref("marionette.port", {port});\n'
            'user_pref("browser.shell.checkDefaultBrowser", false);\n'
            'user_pref("browser.aboutwelcome.enabled", false);\n')
        with (temporary/'exportacao-firefox.log').open('w') as log:
            process = subprocess.Popen(['firefox', '--headless', '--no-remote', '--marionette', '--profile', profile],
                stdout=log, stderr=subprocess.STDOUT, start_new_session=True)
            connection = None
            try:
                deadline = time.monotonic()+90
                while time.monotonic()<deadline:
                    try:
                        connection = socket.create_connection(('127.0.0.1', port), timeout=2)
                        connection.settimeout(90)
                        break
                    except OSError:
                        if process.poll() is not None:
                            raise RuntimeError('Firefox não iniciou; consultar exportacao-firefox.log.')
                        time.sleep(1)
                if connection is None:
                    raise TimeoutError('Marionette não ficou disponível no perfil temporário.')
                def receive():
                    length = b''
                    while not length.endswith(b':'):
                        chunk = connection.recv(1)
                        if not chunk:
                            raise EOFError('Firefox encerrou o protocolo de impressão.')
                        length += chunk
                    pending = int(length[:-1])
                    data = b''
                    while len(data)<pending:
                        chunk = connection.recv(pending-len(data))
                        if not chunk:
                            raise EOFError('Resposta de impressão incompleta.')
                        data += chunk
                    return json.loads(data)
                receive()
                sequence = 0
                def command(name, values):
                    nonlocal sequence
                    sequence += 1
                    data = json.dumps([0, sequence, name, values]).encode()
                    connection.sendall(str(len(data)).encode()+b':'+data)
                    response = receive()
                    if response[:2] != [1, sequence]:
                        raise RuntimeError('Resposta Marionette não corresponde ao comando enviado.')
                    if response[2]:
                        raise RuntimeError(str(response[2]))
                    return response[3]
                command('WebDriver:NewSession', {'capabilities': {}})
                command('WebDriver:Navigate', {'url': html.as_uri()})
                result = command('WebDriver:Print', {'background': True, 'orientation': 'portrait',
                    'page': {'width': 21.0, 'height': 29.7}, 'margin': {'top': 3.0, 'bottom': 2.0, 'left': 3.0, 'right': 2.0},
                    'shrinkToFit': True})
                encoded = result.get('value') if isinstance(result, dict) else result
                pdf = base64.b64decode(encoded)
                if not pdf.startswith(b'%PDF-'):
                    raise RuntimeError('Firefox não retornou um PDF válido.')
                rendered = work/'sem-anexos.pdf'
                rendered.write_bytes(pdf)
                command('WebDriver:DeleteSession', {})
            finally:
                if connection:
                    connection.close()
                if process.poll() is None:
                    os.killpg(process.pid, signal.SIGTERM)
                    process.wait(timeout=15)
        attach_artifacts(rendered, work).replace(OUTPUT)
    print('PDF com anexos gerado em docs/relatorio.pdf.')


if __name__ == '__main__':
    main()
