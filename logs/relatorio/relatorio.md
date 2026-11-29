# Projeto de Infraestrutura de uma Empresa

Universidade Federal de Pelotas\
Centro de Desenvolvimento Tecnológico\
Redes de Computadores\
Nome: Gabriel Galski Machado

## 1 Objetivo e topologia

A Cardeal Ltda. precisa de uma rede interna para acessar a página da empresa, compartilhar arquivos e trocar e-mails. Os funcionários também precisam acessar sites externos. O projeto atende a esse cenário com três máquinas virtuais Debian 13 (amd64), executadas no VirtualBox sobre o Ubuntu 26.04 LTS.

A rede interna `cardeal-lan` funciona como um switch Ethernet virtual. Cliente e servidor trocam dados diretamente nesse segmento. Para acessar a internet, o cliente envia os pacotes ao gateway, que os encaminha pela interface WAN. A figura apresenta a topologia implantada.

![Figura 1 — Topologia da infraestrutura Cardeal. Fonte: elaboração própria.](../../topologia/topologia.png){width=106mm}

| Máquina | Recursos | Interfaces e função |
|---|---|---|
| cardeal-gw | 1 vCPU, 512 MiB de RAM, VDI de 8 GiB | LAN `enp0s8` com `192.168.50.1/24`. WAN `enp0s3` em NAT, com IP observado `10.0.2.15/24`. Distribui endereços e encaminha tráfego externo. |
| cardeal-srv | 2 vCPU, 1.024 MiB de RAM, VDI de 16 GiB | LAN `enp0s3`, IP fixo `192.168.50.10/24`. Oferece DNS, Web, SMB e correio. |
| cardeal-cli | 1 vCPU, 512 MiB de RAM, VDI de 8 GiB | LAN `enp0s3`, IP observado `192.168.50.100/24` por DHCP. Representa a estação de trabalho dos funcionários e gera o tráfego dos testes. |

## 2 Endereçamento e acesso entre redes

A LAN é `192.168.50.0/24`, com máscara `255.255.255.0` e broadcast `192.168.50.255`. O Kea distribui de `192.168.50.100` a `192.168.50.200`, inclusive. A concessão dura 3.600 segundos e informa o gateway `192.168.50.1`, o DNS `192.168.50.10` e o domínio de busca `cardeal.local`. Os IPs fixos do gateway e do servidor ficam fora da faixa dinâmica.

Na WAN virtual `10.0.2.0/24`, o VirtualBox fornece a rota via `10.0.2.2`. O gateway Debian habilita encaminhamento IPv4 e usa nftables para permitir tráfego da LAN para a WAN e as respectivas respostas. O gateway traduz o endereço de origem com masquerade, e o NAT do VirtualBox usa a conexão existente do Ubuntu para sair à internet. O firewall bloqueia novas conexões da WAN para a LAN.

Servidor e cliente permanecem apenas na LAN após a preparação. O Ubuntu administra as VMs por SSH em `127.0.0.1:2222`, com redirecionamento local ao gateway e salto SSH para a VM desejada. As comparações antes e depois registraram interfaces, endereços estáveis, rotas IPv4 e configuração de resolução do Ubuntu sem alterações.

## 3 Serviços e protocolos

A tabela identifica as camadas da aplicação até a rede no cenário observado. Os quadros circulam por Ethernet virtual na LAN. O ARP permite localizar o endereço de enlace do próximo salto. O teste de ping usa ICMP no nível de rede.

| Serviço | Aplicação | Transporte | Rede |
|---|---|---|---|
| Configuração automática | DHCPv4 (Kea) | UDP, servidor 67 e cliente 68 | IPv4 |
| Resolução de nomes | DNS (BIND 9) | UDP e TCP 53 | IPv4 |
| Página interna | HTTP/1.1 (Apache) | TCP 80 | IPv4 |
| Arquivos | SMB2/SMB3 (Samba) | TCP 445 | IPv4 |
| Envio e leitura de correio | SMTP (Postfix) e IMAP (Dovecot) | TCP 25 e 143 | IPv4 |
| Acesso a site externo | HTTPS | TCP 443 | IPv4 |
| Administração | SSH/SCP | TCP 22 nas VMs | IPv4 |

**DNS.** O BIND atende em `192.168.50.10` e mantém a zona `cardeal.local` e a zona reversa. Os registros A de `www`, `mail`, `files`, `ns` e `srv` apontam para o servidor. O nome `gw` aponta para `192.168.50.1`. O MX do domínio prioriza `mail.cardeal.local` com valor 10. Os registros PTR identificam gateway e servidor. Consultas externas são encaminhadas a `10.0.2.3`, o resolvedor do NAT do VirtualBox.

**Web.** O Apache escuta em `192.168.50.10:80`. O VirtualHost `www.cardeal.local` entrega a página estática e seu CSS a partir de `/var/www/cardeal`.

**Arquivos.** O Samba publica `//files.cardeal.local/compartilhado` a partir de `/srv/samba/compartilhado`. Ana e Bruno se autenticam e têm leitura e escrita pelo grupo `funcionarios`. O modo `2770` mantém o grupo nos novos objetos do diretório e os arquivos usam `0660`. O compartilhamento exige assinatura SMB e recusa convidados.

**Correio.** O Postfix aceita envios da LAN destinados a `ana@cardeal.local` e `bruno@cardeal.local`. Entrega cada mensagem na `Maildir` do destinatário, que a consulta pelo Dovecot com login próprio. As duas contas são usadas a partir da mesma VM cliente. A demonstração usa SMTP sem autenticação de remetente e IMAP autenticado, ambos sem TLS na LAN isolada para permitir a leitura da captura. A credencial IMAP capturada é fictícia e pública. As senhas SMB são independentes e privadas.

## 4 Demonstração e testes realizados

No Ubuntu, `./lab.sh iniciar` liga as três VMs e aguarda os serviços. `./lab.sh cliente` abre o terminal do cliente. Dentro dele, `./lab.sh testar` executa o aceite integrado. O mesmo comando na raiz do projeto, no Ubuntu, acrescenta verificações da topologia e dos serviços e registra as evidências. Os resultados abaixo foram aprovados nos testes registrados.

| Teste no cliente | O que foi observado |
|---|---|
| `ip -4 addr`, `ip route`, `resolvectl status` | IP do pool, máscara, rota padrão e DNS previstos. |
| `dig @192.168.50.10 www.cardeal.local A` | A resposta trouxe `192.168.50.10`. Também foram testados MX, PTR, DNS sobre TCP e resolução pelas aplicações. |
| `curl -i http://www.cardeal.local/` | HTTP 200 e página Cardeal. O aceite confere também o CSS. |
| `./lab.sh testar-intranet` | Ana enviou um arquivo por SMB e Bruno baixou os mesmos bytes, comprovados por SHA-256. Bruno gravou e Ana leu novamente. O servidor recusou senha inválida e acesso anônimo. |
| `./lab.sh testar-email` | Entrega nos dois sentidos e leitura por IMAP, com conferência de UID, Message-ID, remetente, destinatário e corpo. Destinatário inexistente recebeu SMTP 550 e envio externo recebeu 554. |
| `curl -I https://deb.debian.org/debian/` | HTTP 200 de um site externo, acessado pela única interface LAN do cliente através do gateway. |

No Ubuntu, `./lab.sh testar-sem-wan` desconecta a WAN virtual e confirma os serviços da LAN e a perda da saída externa. `./lab.sh testar-falha` desliga o gateway. O cliente já configurado mantém acesso aos serviços locais e volta a acessar a internet após a recuperação. `./lab.sh testar-detector` para o Apache, exige reprovação da intranet e confirma a recuperação depois de restaurá-lo.

O comando `./lab.sh testar-persistencia` comparou arquivos, mensagens, contas e permissões antes e depois de reiniciar e reaplicar as configurações. As comparações foram feitas antes de reenviar arquivos ou mensagens de teste. A reconstrução com `./lab.sh reconstruir` usou três novos discos derivados da imagem Debian base e a LAN isolada `cardeal-validacao`. Os serviços foram aprovados após provisionamento e reinício. As VMs originais voltaram ao funcionamento ao fim da validação.

Os arquivos `teste-integrado.txt`, `persistencia.json`, `teste-sem-wan.txt`, `teste-falha-gateway.txt`, `detector.json` e `reconstrucao.json` ficam em `evidencias/v1.0.0/verificacao/`. O provisionamento e o reinício do ambiente reconstruído estão em `evidencias/v1.0.0/reconstrucao/`.

Os validadores de BIND, Apache, Samba, Postfix, Dovecot e nftables aprovaram suas configurações. Os registros de recursos e pacotes identificam VirtualBox 7.2.6, Kea 2.6.3, BIND 9.20.30, Apache 2.4.69, Samba 4.22.11, Postfix 3.10.13 e Dovecot 2.4.1.

## 5 Capturas e análise no Wireshark

Os quadros abaixo vêm das quatro capturas originais de `wireshark/`. O DHCP foi coletado na interface LAN do gateway durante o reinício do cliente. DNS, HTTP e correio foram coletados na interface LAN do cliente. A abertura dos quatro arquivos no Wireshark foi validada e as contagens foram conferidas no TShark. Uma segunda coleta está preservada separadamente em `evidencias/v1.0.0/verificacao/wireshark/`.

### 5.1 DHCP — dhcp.pcapng (5 quadros)

| Quadro | Mensagem | IP de origem | IP de destino |
|---|---|---|---|
| 2 | Discover | 0.0.0.0 | 255.255.255.255 |
| 3 | Offer | 192.168.50.1 | 192.168.50.100 |
| 4 | Request | 0.0.0.0 | 255.255.255.255 |
| 5 | ACK | 192.168.50.1 | 192.168.50.100 |

O cliente procura um servidor por broadcast, recebe a oferta e solicita o endereço. O ACK confirma a concessão e as opções de rede. O quadro 1 registra o DHCP Release do desligamento anterior. Na troca, o cliente usa UDP 68 e o servidor UDP 67.

### 5.2 DNS — dns.pcapng (12 quadros)

No quadro 1, o cliente `192.168.50.100` consulta por UDP o registro A de `www.cardeal.local`. No quadro 2, o DNS `192.168.50.10` responde que o nome aponta para `192.168.50.10`. Os quadros 6 e 8 mostram a consulta e a resposta MX de `cardeal.local` sobre TCP.

### 5.3 HTTP — http.pcapng (10 quadros)

Os quadros 1, 2 e 3 mostram SYN, SYN/ACK e ACK entre o cliente e o servidor na porta TCP 80. No quadro 4, o cliente envia `GET /` com `Host: www.cardeal.local`. A URL solicitada é `http://www.cardeal.local/`. No quadro 6, o Apache responde com HTTP 200.

### 5.4 Correio — email.pcapng (172 quadros)

O cliente `192.168.50.100` inicia a conexão TCP à porta 25 no quadro 1. O primeiro texto SMTP é a saudação 220 enviada pelo servidor `192.168.50.10` no quadro 4. Os quadros 6, 9, 11 e 13 mostram EHLO, MAIL FROM, RCPT TO e DATA. A resposta SMTP 250 confirma o enfileiramento. O Postfix entrega localmente, e outra conexão à porta 143 permite ao destinatário ler a mensagem por IMAP. O FETCH está no quadro 60.

Para reproduzir, rode `./lab.sh capturar` no Ubuntu. O cliente é reiniciado durante o DHCP. O comando grava novas capturas nos caminhos canônicos, por isso os quadros podem mudar. Para visualizar os arquivos já gravados, copie-os para `/tmp` e abra-os no Wireshark:

```bash
CAPTURAS=$(mktemp -d /tmp/cardeal-wireshark.XXXXXX)
cp wireshark/*.pcapng "$CAPTURAS/"
wireshark -r "$CAPTURAS/dhcp.pcapng"
```

Os filtros são `dhcp`, `dns`, `tcp.port == 80` e `smtp || imap`. Em **Analyze → Follow → TCP Stream** é possível acompanhar a conversa TCP selecionada. O PDF inclui os quatro arquivos originais como anexos extraíveis. A topologia aparece na Figura 1 e também acompanha o PDF em SVG.

## 6 Decisões, dificuldades e entrega dos scripts

A separação em gateway, servidor e cliente permite observar a distribuição de IPs, o roteamento e as aplicações a partir de outra máquina. Reunir os serviços no servidor e usar Debian sem interface gráfica reduz o consumo de memória. As três VMs têm 1 GiB de swap cada. O VirtualBox fornece a LAN virtual e a saída NAT. A solução usa ferramentas de execução local e dispensa serviços pagos.

| Dificuldade encontrada | Solução aplicada |
|---|---|
| O caminho do projeto contém espaços e o SSH usa salto. | A automação usa um caminho relativo para a configuração SSH e executa a partir da raiz do projeto. |
| O SSH ficava disponível antes de o DNS responder. | A inicialização aguarda os serviços e uma consulta DNS funcional antes do aceite. |
| O AppArmor restringia a leitura de capturas na pasta do projeto. | O TShark analisa cópias em diretório temporário, preservando a política do Ubuntu. |
| Dovecot 2.4 usa formato de configuração diferente. | Os modelos usam a sintaxe da versão instalada, validada com `doveconf -n`. |
| O primeiro envio de teste criou dois cabeçalhos Message-ID. | O Swaks passou a substituir o cabeçalho automático. O teste confere um único ID e o conteúdo lido por IMAP. |
| Era preciso verificar dados após reaplicação e reinício. | Inventários com SHA-256, UID, GID e modos foram comparados antes das novas transferências. |

O preparo administrativo do Ubuntu usa `src/host/preparar-ambiente.sh` nos modos `--plan`, `--install` e `--check`. O modo de instalação requer privilégios administrativos. Depois, `./lab.sh preparar` verifica o SHA-512 da imagem oficial Debian, cria os discos e inicializa as VMs com NoCloud. `./lab.sh atualizar` reaplica os serviços nas VMs existentes. As dependências estão em `requirements.txt` e nos manifestos `config/packages/`.

| Fonte entregue | Responsabilidade |
|---|---|
| `lab.sh`, `src/host/lab.py` e `src/host/validacao.py` | Orquestrar VMs, executar configurações por SSH e coordenar testes, capturas e reconstrução. |
| `src/gateway/configurar-rede.sh` | Configurar interfaces, DHCP, encaminhamento e NAT. |
| `src/servidor/configurar-{rede,intranet,email}.sh` | Configurar IP fixo, DNS, Apache, Samba, Postfix e Dovecot. |
| `src/cliente/configurar-{rede,intranet,email}.sh` | Configurar DHCP, ferramentas de acesso e credenciais de teste. |
| `src/common/`, `src/testes/`, `config/` e `templates/` | Funções compartilhadas, testes, parâmetros e modelos dos serviços. |

O anexo `scripts-cardeal.zip` atende ao item 4 do enunciado. As seções 3 e 4 cobrem o item 1, e a seção 5 cobre o item 2. O documento reúne o relatório do item 3.

Repositório do projeto — [https://github.com/GabrielGalski/Redes](https://github.com/GabrielGalski/Redes)
