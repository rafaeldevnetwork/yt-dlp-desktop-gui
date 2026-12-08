"""GUI desktop (Windows) para baixar vídeo/áudio com yt-dlp e converter com FFmpeg.

Interface em CustomTkinter. O usuário cola uma URL, escolhe MP4 (vídeo) ou
MP3 (áudio) e a pasta de destino (padrão: ``~/Downloads``). O download usa a
API Python do yt-dlp; a conversão usa o ``ffmpeg.exe`` que fica na mesma pasta
do programa e, se ausente, é baixado sob confirmação do usuário.

Dependências: ``customtkinter`` e ``yt-dlp`` (ver ``requirements.txt``).

Modo congelado (PyInstaller): o executável não consegue rodar ``pip`` em si
mesmo (``sys.executable`` aponta para o próprio .exe). Nesse modo o app nunca
chama ``pip``; para usar um yt-dlp mais novo é preciso reconstruir o
executável.
"""

from __future__ import annotations

import os
import re
import sys
import threading
import subprocess
import tkinter as tk
import urllib.request
import zipfile
from typing import Any, Dict, Optional

import customtkinter as ctk
from tkinter import filedialog, messagebox

# Mensagens exibidas quando o app está congelado e não pode usar o pip.
MSG_FROZEN_SEM_YTDLP = (
    "O motor yt-dlp não foi encontrado dentro do executável.\n\n"
    "O aplicativo empacotado não instala dependências via pip. "
    "Reconstrua o executável (PyInstaller) em um ambiente com o yt-dlp "
    "instalado e substitua o arquivo atual."
)
MSG_FROZEN_SEM_ATUALIZACAO = (
    "O aplicativo empacotado (.exe) não se atualiza via pip.\n\n"
    "Para usar a versão mais recente do yt-dlp, reconstrua o executável "
    "(PyInstaller) com o yt-dlp atualizado e substitua o arquivo atual."
)

# Remove sequências de escape ANSI (cores) que o yt-dlp pode embutir em _percent_str.
_ANSI_RE = re.compile(r"\x1b\[[0-9;]*[A-Za-z]")
_NUMERO_RE = re.compile(r"\d+(?:\.\d+)?")


def esta_congelado() -> bool:
    """Indica se o programa roda como executável congelado (PyInstaller)."""
    return bool(getattr(sys, "frozen", False))


# O programa tenta buscar o motor yt-dlp. Se não achar, ele mesmo instala ANTES de abrir a tela.
try:
    import yt_dlp
except ImportError:
    if esta_congelado():
        # sys.executable é o próprio .exe: rodar "pip" nele não faz sentido.
        # Root oculto apenas para poder exibir a messagebox antes da UI existir.
        _root_aviso = tk.Tk()
        _root_aviso.withdraw()
        messagebox.showerror("Motor yt-dlp ausente", MSG_FROZEN_SEM_YTDLP)
        _root_aviso.destroy()
        sys.exit(1)
    print("Motor yt-dlp ausente. Instalando dependências automaticamente...")
    # Bloqueia a execução até o pip terminar de instalar
    subprocess.run([sys.executable, "-m", "pip", "install", "yt-dlp"], check=True)
    import yt_dlp  # Tenta importar novamente agora com sucesso porque ele foi instalado.


def obter_pasta_do_programa() -> str:
    """Descobre a pasta real e visível onde o usuário colocou o aplicativo."""
    if esta_congelado():
        return os.path.dirname(sys.executable)
    else:
        return os.path.dirname(os.path.abspath(__file__))


def extrair_percentual(texto: Optional[str]) -> Optional[str]:
    """Extrai o número do percentual de progresso informado pelo yt-dlp.

    Aceita entradas como ``" 45.3%"``, ``"100%"``, com códigos ANSI de cor,
    ``None``, ``"N/A"`` ou vazias. Retorna o número como texto (ex.: ``"45.3"``)
    ou ``None`` quando não há número, para que o chamador ignore a atualização
    em vez de lançar exceção.
    """
    if not texto:
        return None
    limpo = _ANSI_RE.sub("", str(texto))
    encontrado = _NUMERO_RE.search(limpo)
    return encontrado.group(0) if encontrado else None


# Configurando a interface visual do programa
ctk.set_appearance_mode("System")
ctk.set_default_color_theme("blue")


class DownloaderApp(ctk.CTk):
    """Janela principal: coleta URL/formato/destino e dispara o download em threads."""

    def __init__(self) -> None:
        super().__init__()
        self.title("DolaYoutuVidDownloader")
        self.geometry("600x420")
        self.destino = os.path.expanduser("~/Downloads")
        self.construir_interface()

    def construir_interface(self) -> None:
        """Monta os elementos visuais na tela."""
        self.url_entry = ctk.CTkEntry(self, placeholder_text="Cole a URL do vídeo que deseja baixar aqui...", width=450)
        self.url_entry.pack(pady=20)

        self.radio_var = ctk.StringVar(value="mp4")
        self.radio_mp4 = ctk.CTkRadioButton(self, text="Vídeo (MP4)", variable=self.radio_var, value="mp4")
        self.radio_mp4.pack(pady=5)
        self.radio_mp3 = ctk.CTkRadioButton(self, text="Áudio (MP3)", variable=self.radio_var, value="mp3")
        self.radio_mp3.pack(pady=5)

        self.btn_dir = ctk.CTkButton(self, text=f"Destino: {self.destino}", command=self.escolher_diretorio, fg_color="#444444")
        self.btn_dir.pack(pady=15)

        self.btn_download = ctk.CTkButton(self, text="Fazer Download e conversão do vídeo", command=self.iniciar_download)
        self.btn_download.pack(pady=5)

        # Caso seja necessário fazer a atualização da ferramenta, este botão atualiza o YT_DLP.
        self.btn_update = ctk.CTkButton(self, text="Atualizar o YT-DLP", command=self.atualizar_ytdlp, fg_color="gray")
        self.btn_update.pack(pady=5)

        self.progress_bar = ctk.CTkProgressBar(self, width=450)
        self.progress_bar.set(0)
        self.progress_bar.pack(pady=20)

        self.status_label = ctk.CTkLabel(self, text="Aguardando...")
        self.status_label.pack()

    def escolher_diretorio(self) -> None:
        """Abre o seletor de pasta e atualiza o destino dos downloads."""
        try:
            dir_selecionado = filedialog.askdirectory(initialdir=self.destino)
            if dir_selecionado:
                self.destino = dir_selecionado
                self.btn_dir.configure(text=f"Destino: {self.destino}")
        except Exception as e:
            messagebox.showerror("Erro", f"Não foi possível abrir o explorador: {e}")

    def atualizar_ytdlp(self) -> None:
        """Dispara a atualização do yt-dlp em thread (bloqueada no modo congelado)."""
        if esta_congelado():
            # Não executa pip: sys.executable seria o próprio .exe do app.
            messagebox.showinfo("Atualização indisponível", MSG_FROZEN_SEM_ATUALIZACAO)
            return
        threading.Thread(target=self._processo_atualizacao, daemon=True).start()

    def _processo_atualizacao(self) -> None:
        self.after(0, lambda: self.status_label.configure(text="Buscando atualizações..."))
        self.after(0, lambda: self.btn_update.configure(state="disabled"))

        try:
            # O parâmetro --upgrade garante que ele baixe a versão mais recente.
            # text=True: e.stderr vira str (e não bytes); errors="replace" evita
            # UnicodeDecodeError caso o pip emita bytes fora do encoding local.
            subprocess.run(
                [sys.executable, "-m", "pip", "install", "--upgrade", "yt-dlp"],
                check=True,
                capture_output=True,
                text=True,
                errors="replace",
            )
            self.after(0, lambda: self.status_label.configure(text="yt-dlp atualizado com sucesso!"))
        except subprocess.CalledProcessError as e:
            self.after(0, lambda: self.status_label.configure(text="Falha ao atualizar o motor."))
            print(f"Erro de comando: {e.stderr}")
        except Exception:
            self.after(0, lambda: self.status_label.configure(text="Erro inesperado na atualização."))
        finally:
            self.after(0, lambda: self.btn_update.configure(state="normal"))

    def iniciar_download(self) -> None:
        """Valida a entrada, garante o FFmpeg e inicia o download em thread."""
        url = self.url_entry.get().strip()
        formato = self.radio_var.get()

        if not url:
            messagebox.showwarning("Aviso", "Por favor, insira uma URL.")
            return

        pasta_atual = obter_pasta_do_programa()
        caminho_ffmpeg = os.path.join(pasta_atual, "ffmpeg.exe")

        if not os.path.exists(caminho_ffmpeg):
            resposta = messagebox.askyesno(
                "Ferramenta Ausente",
                "O motor de conversão de vídeo (FFmpeg) não foi encontrado.\n\nDeseja baixar automaticamente? (~100MB)"
            )

            if resposta:
                self.btn_download.configure(state="disabled")
                self.status_label.configure(text="Iniciando download da ferramenta...")
                self.progress_bar.set(0)
                threading.Thread(target=self._processo_baixar_ffmpeg, args=(pasta_atual,), daemon=True).start()
            return

        self.btn_download.configure(state="disabled")
        self.status_label.configure(text="Conectando...")
        self.progress_bar.set(0)

        thread = threading.Thread(
            target=self._processo_download,
            args=(url, formato, self.destino, pasta_atual),
            daemon=True
        )
        thread.start()

    def _processo_baixar_ffmpeg(self, pasta_atual: str) -> None:
        try:
            url = "https://github.com/BtbN/FFmpeg-Builds/releases/download/latest/ffmpeg-master-latest-win64-gpl.zip"
            caminho_zip = os.path.join(pasta_atual, "ffmpeg_temp.zip")

            self.after(0, lambda: self.status_label.configure(text="Baixando FFmpeg (~100MB)... Aguarde."))
            urllib.request.urlretrieve(url, caminho_zip)

            self.after(0, lambda: self.status_label.configure(text="Extraindo arquivos..."))

            with zipfile.ZipFile(caminho_zip, 'r') as zip_ref:
                for file_info in zip_ref.infolist():
                    if file_info.filename.endswith("ffmpeg.exe"):
                        file_info.filename = "ffmpeg.exe"
                        zip_ref.extract(file_info, pasta_atual)
                        break

            os.remove(caminho_zip)

            self.after(0, lambda: self.status_label.configure(text="Instalação concluída!"))
            self.after(0, lambda: messagebox.showinfo("Sucesso", "Conversor instalado! Clique em Download novamente."))

        except Exception as e:
            self.after(0, lambda: self.status_label.configure(text="Falha na instalação automática."))
            self.after(0, lambda: messagebox.showerror("Erro de Rede", f"Falha no download:\n{e}"))
        finally:
            self.after(0, lambda: self.btn_download.configure(state="normal"))
            self.after(0, self.progress_bar.set, 1)

    def gancho_de_progresso(self, d: Dict[str, Any]) -> None:
        """Hook de progresso do yt-dlp: atualiza barra e status a partir de ``_percent_str``."""
        if d['status'] == 'downloading':
            # Extração tolerante a ANSI, espaços, None e "N/A": sem número, apenas ignora.
            percentual_str = extrair_percentual(d.get('_percent_str', '0.0%'))

            if percentual_str:
                valor_float = float(percentual_str) / 100.0
                self.after(0, self.progress_bar.set, valor_float)
                self.after(0, lambda: self.status_label.configure(text=f"Baixando: {percentual_str}%"))

        elif d['status'] == 'finished':
            self.after(0, lambda: self.status_label.configure(text="Download concluído! Processando..."))

    def _processo_download(self, url: str, formato: str, destino: str, caminho_ffmpeg: str) -> None:
        """Baixa ``url`` em ``destino``; ``caminho_ffmpeg`` é a pasta que contém o ffmpeg.exe."""
        try:
            opcoes = {
                'outtmpl': os.path.join(destino, '%(title)s.%(ext)s'),
                'progress_hooks': [self.gancho_de_progresso],
                'quiet': True,
                'no_warnings': True,
                'ffmpeg_location': caminho_ffmpeg
            }

            if formato == "mp3":
                opcoes.update({
                    'format': 'bestaudio/best',
                    'postprocessors': [{
                        'key': 'FFmpegExtractAudio',
                        'preferredcodec': 'mp3',
                    }]
                })
            else:
                opcoes.update({
                    'format': 'bv*[ext=mp4]+ba[ext=m4a]/b[ext=mp4]',
                    'merge_output_format': 'mp4'
                })

            with yt_dlp.YoutubeDL(opcoes) as ydl:
                ydl.download([url])

            self.after(0, lambda: self.status_label.configure(text="Arquivo salvo com sucesso!"))

        except yt_dlp.utils.DownloadError as e:
            self.after(0, lambda: self.status_label.configure(text="Erro: URL inválida ou protegida."))
            print(f"Erro de Download: {e}")
        except Exception as e:
            self.after(0, lambda: self.status_label.configure(text="Falha na comunicação."))
            print(f"Erro Crítico: {e}")
        finally:
            self.after(0, lambda: self.btn_download.configure(state="normal"))
            self.after(0, self.progress_bar.set, 1)


if __name__ == "__main__":
    app = DownloaderApp()
    app.mainloop()
