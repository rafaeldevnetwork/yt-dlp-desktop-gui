# yt-dlp Desktop GUI

Interface desktop para Windows, em CustomTkinter, que baixa vídeo (MP4) ou áudio (MP3) com `yt-dlp` e converte com FFmpeg, provisionando as dependências quando estão ausentes.

## Visão Geral

Aplicação de arquivo único (`video_downloader.py`). O usuário informa uma URL, escolhe MP4 ou MP3 e a pasta de destino (padrão: `~/Downloads`). O download usa a API Python do `yt-dlp` em uma thread separada, e a barra de progresso é atualizada pelo gancho `progress_hooks`.

Sequência de inicialização, na ordem em que aparece no código:

1. Importa `customtkinter`, `tkinter` e a biblioteca padrão. Se `customtkinter` não estiver instalado, o programa falha aqui, antes de qualquer verificação.
2. Tenta importar `yt_dlp`. Se falhar e o programa estiver rodando como código-fonte, executa `pip install yt-dlp` com `check=True` e importa novamente. Se estiver congelado (PyInstaller), exibe uma `messagebox` de erro e encerra com código 1, sem chamar `pip`.
3. Monta a janela. O botão "Atualizar o YT-DLP" executa `pip install --upgrade yt-dlp` em thread, exceto no modo congelado, onde exibe um aviso.
4. Ao clicar em "Fazer Download e conversão do vídeo", verifica se `ffmpeg.exe` existe na pasta do programa. Se não existir, pergunta se deve baixá-lo. Se existir, inicia a thread de download.

Comportamento de conversão:

- **MP3:** formato `bestaudio/best` com o pós-processador `FFmpegExtractAudio` (`preferredcodec: mp3`).
- **MP4:** formato `bv*[ext=mp4]+ba[ext=m4a]/b[ext=mp4]` com `merge_output_format: mp4`.
- **Nome do arquivo:** `%(title)s.%(ext)s` dentro da pasta de destino.

## Arquitetura

```mermaid
flowchart TD
    U["Usuário"] --> UI["Interface (CustomTkinter)"]
    UI -->|"import na inicialização"| CHK["Verificação do yt_dlp"]
    CHK -->|"ausente, código-fonte"| PIPI["pip install yt-dlp"]
    CHK -->|"ausente, executável congelado"| MSGF["Mensagem de erro e saída"]
    UI -->|"botão Atualizar, código-fonte"| PIPU["pip install --upgrade yt-dlp (thread)"]
    UI -->|"botão Atualizar, congelado"| MSGU["Aviso: não atualiza via pip"]
    UI -->|"Download, ffmpeg.exe ausente"| FFD["Download do FFmpeg (BtbN, tag latest)"]
    FFD --> FFX["Extração de ffmpeg.exe na pasta do programa"]
    PIPI --> YTD["yt-dlp (YoutubeDL)"]
    PIPU --> YTD
    UI -->|"thread de download"| YTD
    FFX -.->|"ffmpeg_location"| YTD
    YTD -->|"progress_hooks"| UI
    YTD --> OUT["Pasta de destino (~/Downloads)"]
```

O `yt-dlp` é o motor de extração e download. O `FFmpeg` é usado pelo próprio `yt-dlp` para extrair o áudio (MP3) e juntar vídeo e áudio (MP4). O app só informa o caminho da pasta que contém `ffmpeg.exe`, por meio da opção `ffmpeg_location`.

No modo congelado, o executável não consegue rodar `pip` em si mesmo, porque `sys.executable` aponta para o próprio `.exe`. Por isso o app não tenta instalar nem atualizar o `yt-dlp`, e o `yt-dlp` precisa estar dentro do executável no momento do build.

## Stack

- **Python** (validado com 3.14.10; ver [Pré-requisitos](#pré-requisitos))
- **customtkinter** `>=5.2`: interface gráfica (resolvido para `6.0.0` na validação)
- **tkinter**: `filedialog` e `messagebox`
- **yt-dlp** `>=2024.1.0`: download e pós-processamento (resolvido para `2026.12.6` na validação)
- **FFmpeg** (build GPL win64 da BtbN, tag `latest`): conversão e merge, baixado sob confirmação do usuário
- **Bibliotecas padrão:** `threading`, `subprocess`, `urllib.request`, `zipfile`, `re`, `os`, `sys`
- **PyInstaller** (opcional, para empacotamento; não verificado na validação)
- **Sistema-alvo:** Windows (o caminho `ffmpeg.exe` e o build do FFmpeg são fixos para Windows x64)

## Pré-requisitos

- **Sistema operacional:** Windows 11 (único ambiente validado). O código depende de `ffmpeg.exe` e de um build Windows do FFmpeg.
- **Python:** a versão mínima não é declarada no código. O código usa `from __future__ import annotations` (Python 3.7+) e a validação foi feita com **Python 3.14.10**. Outras versões não foram testadas.
- **Tkinter:** o módulo `tkinter` precisa estar disponível no Python (incluído na instalação padrão do Python para Windows e presente no ambiente de validação).
- **Pacotes Python:** `customtkinter` e `yt-dlp`, listados em `requirements.txt`. O `customtkinter` deve estar instalado antes da execução, porque é importado antes do bloco que instala o `yt-dlp`.
- **Rede:** acesso ao PyPI (instalação do `yt-dlp`), ao GitHub (`github.com`, para baixar o FFmpeg) e aos sites de origem dos vídeos.
- **Permissões:** escrita na pasta do programa (onde o `ffmpeg.exe` é gravado) e na pasta de destino escolhida (padrão `~/Downloads`). Não há elevação de privilégio. Instalar em um ambiente Python global é possível, mas recomenda-se um ambiente virtual (`venv`).
- **Variáveis de ambiente:** nenhuma. O código não lê variáveis de ambiente e o repositório não possui `.env.example`.

## Como Executar

### Instalação

```powershell
git clone https://github.com/rafaeldevnetwork/yt-dlp-desktop-gui
cd yt-dlp-desktop-gui
python -m venv .venv
.\.venv\Scripts\activate
pip install -r requirements.txt
```

O `requirements.txt` instala `customtkinter>=5.2` e `yt-dlp>=2024.1.0`. Instale-o antes de rodar o programa: sem `customtkinter`, a importação inicial falha.

### Execução

```powershell
python video_downloader.py
```

Na primeira execução de um download, se `ffmpeg.exe` não estiver na pasta do programa, o app pergunta se deve baixá-lo (cerca de 100 MB). Após a instalação, o arquivo fica ao lado de `video_downloader.py` e o download deve ser iniciado novamente.

### Empacotamento com PyInstaller (não verificado)

```powershell
pip install pyinstaller
pyinstaller --onefile --windowed --collect-all customtkinter video_downloader.py
```

- O `--collect-all customtkinter` costuma ser necessário para incluir os arquivos de recurso do CustomTkinter no executável. Não foi verificado se é indispensável neste projeto.
- **Este empacotamento não foi testado pela validação.** O caminho do executável congelado foi verificado apenas com mocks de `tkinter`, `messagebox` e `subprocess`, sem build real.
- O executável não se atualiza via `pip`. Para usar uma versão nova do `yt-dlp`, é preciso reconstruir o executável.
- Coloque `ffmpeg.exe` na mesma pasta do `.exe`. Em modo congelado, o app procura o FFmpeg nessa pasta.
- Os artefatos `build/`, `dist/`, `*.spec` e `*.exe` estão no `.gitignore` e não devem ser versionados.

## Uso Responsável e Aviso Legal

Este software é disponibilizado para uso pessoal e educacional.

- Respeite os direitos autorais e os Termos de Serviço das plataformas de onde o conteúdo é obtido.
- Baixe apenas conteúdo próprio, de domínio público ou com licença/permissão de uso para esse fim.
- O projeto não hospeda, não distribui e não indexa conteúdo de terceiros.
- O código não contém lógica para contornar DRM, não define opções de cookies, proxy ou autenticação e não trata conteúdo protegido de forma específica. Ele apenas chama o `yt-dlp` com as opções listadas em [Visão Geral](#visão-geral).
- O software é fornecido "como está", sem garantias (ver [Licença](#licença)). A responsabilidade pelo uso, e pelo cumprimento das leis e dos termos aplicáveis, é exclusivamente do usuário.

## Limitações Conhecidas

- **FFmpeg baixado sem verificação de integridade** (`video_downloader.py:218-222`). O binário é baixado da tag mutável `latest` do repositório BtbN/FFmpeg-Builds, sem checksum ou assinatura, sem timeout e sem limite de tamanho (`urllib.request.urlretrieve`). Depois é extraído e executado pelo `yt-dlp`. Fica gravado na pasta do programa.
- **Extração do zip sem validação do conteúdo** (`video_downloader.py:226-233`). A extração seleciona o primeiro membro cujo nome termina em `ffmpeg.exe`, sem limite de tamanho descomprimido e sem validação de hash.
- **Falso sucesso se o zip não contém `ffmpeg.exe`** (`video_downloader.py:228-236`). Nesse caso nada é extraído, mas a interface exibe "Instalação concluída!" e a mensagem de sucesso. O erro só aparece na tentativa de download seguinte, quando o app pede o FFmpeg de novo. Verificado pelo QA.
- **Zip corrompido deixa resíduo** (`video_downloader.py:219`, `226-233`). Se a leitura do zip falhar, `ffmpeg_temp.zip` permanece na pasta do programa. O arquivo está no `.gitignore`.
- **`yt-dlp` instalado ou atualizado em runtime via `pip`, sem pin de versão e sem hashes** (`video_downloader.py:68` e `165`). A instalação acontece no Python em uso, que pode ser o global. Em `video_downloader.py:68`, a instalação ocorre sem confirmação do usuário quando o módulo não existe.
- **Somente Windows.** `ffmpeg.exe` e o build win64 são fixos no código (`video_downloader.py:190` e `219`).
- **Caminho do executável congelado validado somente por mock.** Não houve build PyInstaller real nem execução do executável gerado.
- **Versão do CustomTkinter sem teto.** O `requirements.txt` aceita `>=5.2`. Na validação foi resolvida a versão `6.0.0`, que funcionou nos testes. Uma futura major pode alterar a API.
- **Sem suíte de testes no repositório.** A validação rodou 37 verificações offline, com mocks e sockets bloqueados, fora do repositório. Não há comando de teste para executar.
- **Download completo não executado.** Nenhuma URL real foi baixada na validação; a rede foi bloqueada. Conversão MP3/MP4 com FFmpeg real também não foi exercitada de ponta a ponta.
- **Linters não executados.** `ruff`, `flake8`, `black` e `mypy` não estavam instalados e não foram rodados.
- **Gancho de progresso chamado de outra thread.** `self.after` e `progress_bar.set` são chamados a partir de threads secundárias (`video_downloader.py:221-297`). A validação não reproduziu falha, mas o Tk não garante segurança de thread para essas chamadas.

## Testes e Validação

O repositório não inclui suíte de testes nem comando de teste.

A validação de publicação foi feita em Windows 11 (10.0.26300) com Python 3.14.10, em ambiente virtual isolado. Incluiu:

- instalação de `requirements.txt` no ambiente virtual e importação das dependências;
- compilação do módulo (`py_compile`) e análise estática por busca de padrões perigosos (`shell=True`, `eval`, `exec`, `os.system`, `pickle`, `yaml.load`);
- testes da função `extrair_percentual` e do gancho de progresso com entradas com e sem códigos ANSI, `N/A` e `None`;
- verificação das opções geradas para MP3 e MP4 com `YoutubeDL` simulado, e instanciação de `YoutubeDL` real sem download;
- provisionamento do FFmpeg com `urlretrieve` simulado e zip sintético, incluindo os casos de zip sem `ffmpeg.exe` e zip corrompido;
- fluxo do modo congelado e do modo código-fonte, com `pip` simulado;
- instanciação da janela `DownloaderApp` e destruição imediata.

Essas verificações ficaram fora do repositório e não são reproduzidas por um comando do projeto.

## Estrutura de Pastas

```text
yt-dlp-desktop-gui/
├── .gitattributes        # normalização de fins de linha (LF para .py e .md)
├── .gitignore            # ffmpeg.exe, mídias, build/dist, .venv, relatórios
├── LICENSE               # licença MIT
├── README.md
├── requirements.txt      # customtkinter e yt-dlp
└── video_downloader.py   # aplicação completa (GUI, download e provisionamento)
```

## Licença

Distribuído sob a licença MIT. Veja o arquivo [`LICENSE`](LICENSE).
