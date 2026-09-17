# PortaSerial Studio

Terminal serial desktop com simulador, gráfico de medições e exportação CSV.
Projeto de **Franklin Martins / Franklem**. Versão inicial **0.1.0**.

## Comece no Linux Mint / Ubuntu

Extraia esta pasta em `~/Documentos/GitHub/portaserial-studio` e execute:

```bash
cd ~/Documentos/GitHub/portaserial-studio
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -e .
portaserial-studio
```

A instalação inicial baixa dependências; depois o aplicativo funciona offline.
Caso o sistema informe ausência de `venv`, instale `python3-venv` pelo gerenciador
de pacotes. Se Qt não abrir no X11, confira as dependências indicadas na mensagem;
Linux Mint normalmente já tem as bibliotecas gráficas, mas instalações mínimas
podem precisar de `libxcb-cursor0`, `libegl1` e `libopengl0`.

Na janela, selecione **Simulador (dados sintéticos)** e clique em **Conectar**.
O simulador gera temperatura e tensão de exemplo a 5 Hz; não mede sensores reais.
Digite `STATUS` e pressione Enter para experimentar TX/RX. O simulador ecoa
comandos e não implementa protocolos de dispositivos.

## Windows (código-fonte)

Use Python 3.12 de 64 bits. No PowerShell, dentro da pasta:

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e .
.\.venv\Scripts\portaserial-studio.exe
```

Essa versão não inclui instaladores. O código foi testado no Linux, com Qt
offscreen; Windows e hardware físico ainda precisam de validação. A configuração
do GitHub Actions inclui os dois sistemas, mas não foi executada remotamente.

## Recursos implementados

- Descoberta de portas locais, baud rate, 5–8 bits, paridade N/E/O, 1/2 stop bits,
  controle de fluxo RTS/CTS ou XON/XOFF.
- Uma conexão por janela; worker dedicado, sem bloquear a leitura na interface.
- Terminal ASCII/HEX, timestamps UTC opcionais, envio ASCII ou bytes hexadecimais,
  terminadores LF/CRLF/CR/nenhum. Bytes não imprimíveis aparecem como `\xNN`.
- Parsing de uma medição `nome=valor` por linha, delimitada por LF ou CRLF.
- Seleção de canal, valor atual e gráfico das últimas 300 amostras.
- Temas claro/escuro e exportação dos blocos RX/TX em CSV, com bytes originais em hex.
- Dados em memória; nenhum servidor, conta, telemetria ou upload de sessão.

## Testar com Arduino / ESP32

1. Carregue `examples/sensor_demo.ino` em uma placa compatível. Esse sketch
   também gera valores sintéticos, para validar o transporte USB/serial.
2. Feche o monitor serial da IDE para liberar a porta.
3. No aplicativo, clique em Atualizar portas e escolha a porta correta.
4. Use 115200 baud, 8 bits, N, 1 stop bit, sem controle de fluxo.
5. Clique em Conectar e selecione o canal desejado.

No Linux, se receber “Permission denied”, confira se seu usuário pertence ao
grupo que possui o dispositivo. Em Mint/Ubuntu geralmente é `dialout`:

```bash
sudo usermod -aG dialout "$USER"
```

Depois saia e entre novamente na sessão do Linux. Não execute o aplicativo como
root. Algumas placas reiniciam ao abrir a porta devido ao estado de DTR/RTS;
o MVP usa os padrões do pySerial.

## Memória e integridade da captura

O terminal exibe até 2.000 blocos; a sessão guarda os últimos 10.000 blocos em
memória. A exportação contém apenas os blocos ainda retidos. Não há gravação
contínua em disco. Cada bloco representa uma leitura/escrita do transporte,
não necessariamente uma linha completa do protocolo. A coluna HEX preserva
os bytes e a coluna ASCII serve para leitura humana.

O parser aceita até 32 canais, 300 amostras por canal e 8.192 bytes por linha;
linhas maiores são descartadas até o próximo LF e contabilizadas no rodapé.
Se a fila de entrada encher, a captura para e informa o erro para evitar
continuar um gráfico com quadros incompletos. A exportação CSV neutraliza
prefixos de fórmulas na coluna de texto, preservando os bytes na coluna HEX.

Ao reconectar, a sessão anterior é limpa após confirmação. Limpar sessão também
pede confirmação. Fechar a janela descarta a memória: exporte antes de sair.
As configurações e o tema ainda não são persistidos entre execuções.

## Testes

```bash
python -m pip install -e ".[dev]"
python -m pytest -q
```

Cobertura funcional: quadros fragmentados, CRLF, linhas excessivas, números
inválidos, codificação ASCII/HEX, exportação binária, injeção de fórmula em CSV,
loopback serial, limites de fila, porta inexistente, rejeição de transporte de
rede, simulador, envio pela interface, tema e encerramento do worker.

## GitHub Desktop

O repositório remoto ainda não foi criado. Nome sugerido: `portaserial-studio`.

1. Extraia a pasta em `~/Documentos/GitHub/portaserial-studio`.
2. Em **File → Add local repository**, selecione essa pasta.
3. Se o Desktop informar que não é um repositório, use **create a repository here**.
   Confira o caminho para não criar uma pasta duplicada.
4. Revise os arquivos, faça o commit inicial e use **Publish repository**.
5. Escolha a visibilidade desejada. O `.gitignore` exclui ambientes e caches.

Não há tokens, senhas, credenciais nem dados de sessões no pacote.

## Próximas versões

- **0.2:** múltiplas portas em abas, perfis persistentes, envio periódico e macros
  de comandos (sem shell), parsing CSV configurável.
- **0.3:** gravação contínua com rotação, retomada de sessões, instaladores
  Linux/Windows e testes físicos em adaptadores USB e placas diferentes.
- **1.0:** estabilidade, documentação pública e uma landing page com sitemap.xml.
  O MVP desktop não publica páginas web e, portanto, não precisa de sitemap.

## Arquitetura e referências

`core.py` contém parser e exportação; `transport.py` isola I/O em uma thread;
`app.py` contém a interface Qt e desenha o gráfico localmente. A interface consulta
filas limitadas a cada 50 ms; a atualização gráfica é independente da porta.
Dependências fixadas para reprodução: PySide6 6.8.3 e pySerial 3.5. Essas versões
foram instaladas e testadas, não são apresentadas como as mais recentes.

Referências oficiais consultadas em 17/09/2026:

- [Qt for Python — início](https://doc.qt.io/qtforpython-6/gettingstarted.html)
- [pySerial — API, timeouts e parâmetros](https://pyserial.readthedocs.io/en/latest/pyserial_api.html)
- [pySerial — loopback para testes](https://pyserial.readthedocs.io/en/latest/url_handlers.html)

A imagem conceitual gerada na conversa é uma referência de design; a captura em
`docs/interface-v0.1.png` mostra a interface real desta implementação.
