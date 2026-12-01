# Monitor de Bateria de Fone Bluetooth

Sistema leve para monitorar a porcentagem da bateria de fones Bluetooth conectados no Linux (Ubuntu/GNOME), composto por:

1. **Extensão nativa para GNOME Shell 46** — exibe um ícone na barra superior (ao lado de Wi-Fi, Bluetooth e Áudio) com:
   - **Tooltip ao passar o mouse** mostrando o nome do fone e a porcentagem da bateria.
   - **Menu ao clicar** com opção de exibir a `%` fixa ao lado do ícone e ativar/desativar notificações (configurações persistentes via GSettings/`dconf`).
   - **Alertas nativos** ao conectar o fone e quando a bateria atinge **20%**, **10%** e **5%** (sem repetir notificações até recarregar ou reconectar).
2. **CLI Python (`bt-battery`)** — consulta rápida no terminal, modo em tempo real (`--watch`), saída `--json` e `--daemon` para notificações fora do GNOME, lendo direto do BlueZ (`org.bluez.Battery1`) com fallback para UPower.

---

## Requisitos

- Linux com **BlueZ** (`bluetoothd`) ativo
- **GNOME Shell 46** (para a extensão da barra superior; ex.: Ubuntu 24.04)
- Python 3.10+ e pacotes do sistema:
  ```bash
  sudo apt update
  sudo apt install -y python3-dbus python3-gi gir1.2-notify-0.7 libglib2.0-bin
  ```

> **Dica:** caso algum fone não reporte bateria no Linux, verifique se o recurso experimental/BlueZ Battery está ativo no sistema ou se o perfil do dispositivo suporta HFP/Battery Service.

---

## Instalação

### Opção 1: Pelo código-fonte (Extensão GNOME + CLI)

```bash
git clone https://github.com/SEU-USUARIO/saber-porcentagem-do-fone.git
cd saber-porcentagem-do-fone
chmod +x install.sh uninstall.sh package.sh
./install.sh
```

O script `install.sh` verifica as dependências, compila os schemas GSettings, vincula a extensão em `~/.local/share/gnome-shell/extensions/bt-battery-monitor@local`, instala o comando `bt-battery` em `~/.local/bin/bt-battery` e ativa a extensão.

> **Primeira instalação no Wayland:** se o comando `gnome-extensions enable bt-battery-monitor@local` avisar que não encontrou a extensão, encerre a sessão (logout) e entre novamente para o GNOME Shell carregá-la, depois execute:
> ```bash
> gnome-extensions enable bt-battery-monitor@local
> ```

### Opção 2: Apenas pelo pacote `.zip` da extensão (Releases)

Se você baixou o arquivo `bt-battery-monitor@local.shell-extension.zip` na aba **Releases**:

```bash
gnome-extensions install bt-battery-monitor@local.shell-extension.zip --force
gnome-extensions enable bt-battery-monitor@local
```

*(No Wayland, faça logout e login novamente caso a extensão recém-instalada ainda não apareça.)*

### Opção 3: Instalar somente a CLI via `pip` / `pipx`

```bash
pip install .
```

---

## Uso

### Na barra superior do GNOME
- **Passe o mouse** sobre o ícone de fone na barra superior para ver o nome e a `%` da bateria.
- **Clique no ícone** para abrir o menu e alternar:
  - **Mostrar % na barra**: mantém a porcentagem visível ao lado do ícone (salvo automaticamente entre reinicializações).
  - **Notificações de bateria**: ativa/desativa avisos de conexão e bateria baixa.
  - **Atualizar agora**: força nova leitura no BlueZ.

### Pela linha de comando (`bt-battery`)

```bash
# Lista fones pareados e conectados
bt-battery

# Mostra apenas dispositivos de áudio conectados
bt-battery --connected-only

# Inclui dispositivos Bluetooth que não são de áudio (mouse, teclado, etc.)
bt-battery --all

# Monitoramento contínuo no terminal (com notificações desktop)
bt-battery --watch --notify

# Saída estruturada em JSON
bt-battery --json
```

### Serviço em segundo plano (`systemd --user`, opcional)

Se usar outro ambiente gráfico (sem a extensão do GNOME) e quiser o monitor em segundo plano:

```bash
mkdir -p ~/.config/systemd/user
cp systemd/bt-battery.service ~/.config/systemd/user/
systemctl --user enable --now bt-battery.service
```

*(Evite habilitar o serviço junto com a extensão do GNOME para não receber notificações duplicadas.)*

---

## Gerar pacote para distribuição

Para gerar o `.zip` instalável da extensão em `dist/`:

```bash
./package.sh
```

---

## Testes

```bash
python3 -m unittest discover -s tests -v
```

---

## Desinstalação

```bash
./uninstall.sh
```

---

## Licença

Distribuído sob a licença **GNU GPL-3.0**. Veja o arquivo [LICENSE](LICENSE) para mais detalhes.
