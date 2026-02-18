# save-clipboard-history

Small Linux clipboard history daemon for Ubuntu.

## Behavior

- Captures newly copied text from the system clipboard.
- Stores entries as a stack (newest item first).
- Keeps history if the daemon restarts.
- Flushes automatically after a full reboot/hard shutdown by checking Linux `boot_id`.

## Requirements

Install Python 3 and one clipboard backend:

- Wayland: `wl-clipboard` (`wl-paste`)
- X11: `xclip` or `xsel`

Ubuntu install:

```bash
sudo apt update
sudo apt install -y python3 wl-clipboard xclip
```

## Install as a background service

```bash
chmod +x install_user_service.sh clipboard_history.py
./install_user_service.sh
```

Then verify:

```bash
systemctl --user status clipboard-history.service
```

## Commands

Show current history:

```bash
python3 clipboard_history.py show
```

Clear history:

```bash
python3 clipboard_history.py clear
```

Run manually (foreground):

```bash
python3 clipboard_history.py run --max-items 500 --poll-interval 0.5
```

## Notes

- This tracks text clipboard content only.
- Duplicate consecutive copies are ignored.
- Optional: set `CLIPBOARD_HISTORY_STATE_DIR` to store history somewhere else.
