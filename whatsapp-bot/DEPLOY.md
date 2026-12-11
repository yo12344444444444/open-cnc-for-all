🇮🇱 [לגרסה בעברית](DEPLOY.he.md)

# 🚀 Deploying the bot 24/7, for free

Two options:

- **A. Oracle Cloud "Always Free" VM (recommended).** A small Linux server in the cloud that's on 24/7 and costs $0.
- **B. Your Windows PC (fallback).** Works while the PC is on. Uses PM2 and starts automatically when you log in.

> Before deploying: make sure `npm run cli` works on your own computer, and that you've read the **ban-risk
> warning** in [README.md](README.md).

---

## A. Oracle Cloud Always Free (ARM, Ubuntu)

### A1. Create the account
1. Go to **[cloud.oracle.com/free](https://www.oracle.com/cloud/free/)** → *Start for free*.
2. Use your real details. A **credit/debit card is required for identity verification**. Always Free resources are not charged.
   Prepaid or virtual cards are often rejected.
3. **Home region:** pick one close to you (e.g. *Israel Central (Jerusalem)* or *Germany Central (Frankfurt)*).
   ⚠️ You **can't change it later**, and free ARM capacity depends on the region. Frankfurt, Amsterdam and Jerusalem are common choices.
4. Wait for the "your account is ready" email (minutes, sometimes a few hours).

> Stay on the **Free Tier** account type. Don't click "Upgrade to Pay As You Go" unless you understand
> that resources beyond the free limits would then be billed.

### A2. Check the current free limits
Oracle changed the Always Free ARM allowance in 2026. Reports say it went from 4 OCPU / 24 GB down to **2 OCPU / 12 GB**
in total, and some instances that were bigger than the new limit got disabled. Before creating anything, open
**[Always Free Resources](https://docs.oracle.com/en-us/iaas/Content/FreeTier/resourceref.htm)** and note the current
`VM.Standard.A1.Flex` limit. **This bot needs far less**: 1 OCPU and 6 GB is plenty (it uses about 200–400 MB of RAM).

### A3. Create the VM
1. Console (☰ menu) → **Compute → Instances → Create instance**.
2. **Name:** `whatsapp-bot`.
3. **Image and shape → Edit:**
   - Image: **Canonical Ubuntu 24.04** (the plain one, *not* "Minimal" and not the GPU one). The aarch64 build is chosen automatically for ARM.
   - Shape: **Change shape → Ampere → VM.Standard.A1.Flex** → **1 OCPU, 6 GB memory**.
     Look for the **"Always Free-eligible"** tag. If it's missing, you're over the limit.
4. **Networking:** keep the defaults (new VCN, public subnet, **assign a public IPv4 address = yes**).
5. **Add SSH keys → Generate a key pair for me → Save private key** (a `.key` file). **Keep this file safe.**
   It's the only way into the server.
6. **Boot volume:** leave the default (about 47 GB, free).
7. **Create.** After a minute or two the status turns green **RUNNING**. Copy the **Public IP address**.

#### "Out of capacity for shape VM.Standard.A1.Flex"
This is common. Free ARM capacity runs out per region. Options:
- Try **another Availability Domain** (AD-1/2/3 dropdown in "Placement"), if your region has several.
- **Retry later.** Capacity frees up all the time; early morning or late night often works. Retrying every so often over a day or two usually succeeds.
- **Use the free AMD micro VM instead**: shape **VM.Standard.E2.1.Micro** (AMD, 1/8 OCPU, 1 GB RAM, Always Free).
  The bot runs fine on it. Use the **PM2 path (A7-B)**, not Docker builds, and add swap (A5), because 1 GB of RAM is tight for compiling.

### A4. Connect with SSH
**Windows (PowerShell):**
```powershell
# put the key somewhere safe, then lock its permissions (SSH refuses keys anyone can read)
mkdir $HOME\.ssh -Force; move $HOME\Downloads\ssh-key-*.key $HOME\.ssh\oracle.key
icacls $HOME\.ssh\oracle.key /inheritance:r /grant:r "$($env:USERNAME):(R)"
ssh -i $HOME\.ssh\oracle.key ubuntu@<PUBLIC_IP>
```
**Mac/Linux:**
```bash
chmod 600 ~/Downloads/ssh-key-*.key
ssh -i ~/Downloads/ssh-key-*.key ubuntu@<PUBLIC_IP>
```
Type `yes` the first time. You're in when the prompt reads `ubuntu@whatsapp-bot:~$`.

### A5. Prepare the server
```bash
sudo apt update && sudo apt -y upgrade
sudo apt -y install git ca-certificates curl
sudo timedatectl set-timezone Asia/Jerusalem

# 2 GB swap: a safety net (required on the 1 GB AMD micro VM)
sudo fallocate -l 2G /swapfile && sudo chmod 600 /swapfile && sudo mkswap /swapfile && sudo swapon /swapfile
echo '/swapfile none swap sw 0 0' | sudo tee -a /etc/fstab
```

### A6. Firewall
The bot only makes **outgoing** connections (WhatsApp, Google). It needs **no open ports**. Keep the server locked down:
- In Oracle's console, the default security list only allows SSH (port 22) in. **Leave it that way.** Don't add rules.
- On the VM, Ubuntu images from Oracle ship with iptables rules that block everything except SSH. Leave them alone.
  (Don't install a web server or open ports for this bot.)
- Optional: `sudo apt -y install unattended-upgrades` keeps security patches automatic (often already on).

### A7. Install and run: pick ONE way

#### A7-A. Docker (recommended on the ARM VM)
```bash
# install Docker (official convenience script)
curl -fsSL https://get.docker.com | sudo sh
sudo usermod -aG docker $USER && newgrp docker

# get the code
git clone https://github.com/<you>/open-cnc-for-all.git
cd open-cnc-for-all/whatsapp-bot
mkdir -p data logs           # must exist before the first start (owned by you, not root)
cp .env.example .env
nano .env                    # fill in GEMINI_API_KEY and ADMIN_NUMBER  (Ctrl+O Enter = save, Ctrl+X = exit)

docker compose up -d --build # first build takes a few minutes
docker compose logs -f       # ← the PAIRING CODE appears here
```
On your phone: WhatsApp → Settings → **Linked devices → Link a device → Link with phone number instead** → enter the code.
When you see `✅ connected to WhatsApp`, press **Ctrl+C**. That only stops *watching* the logs; the bot keeps running.

`restart: unless-stopped` brings it back after crashes and server reboots.

#### A7-B. PM2 (no Docker; use this on the 1 GB AMD VM)
```bash
# Node.js 22 LTS from NodeSource
curl -fsSL https://deb.nodesource.com/setup_22.x | sudo -E bash -
sudo apt -y install nodejs build-essential fonts-dejavu-core fonts-noto-color-emoji
sudo npm i -g pm2

git clone https://github.com/<you>/open-cnc-for-all.git
cd open-cnc-for-all/whatsapp-bot
npm ci && npm run build
cp .env.example .env && nano .env

pm2 start ecosystem.config.cjs
pm2 logs whatsapp-bot        # ← PAIRING CODE appears here; Ctrl+C to stop watching
pm2 save
pm2 startup                  # prints one sudo command; copy-paste and run it → auto-start on reboot
```

### A8. First run in WhatsApp
1. Open **"Message yourself"** on your phone and send `/groups`. The bot replies with every group and its id.
2. Put the test group's id in `.env` → `ALLOWED_GROUPS=…@g.us`.
3. Restart: `docker compose up -d` (Docker) or `pm2 restart whatsapp-bot` (PM2).
4. In the test group: `!בוט מה קורה`. 🎉
5. Tell the group there's a bot (see the README for a suggested message).

### A9. Day-to-day
| | Docker | PM2 |
|---|---|---|
| Live logs | `docker compose logs -f --tail 100` | `pm2 logs whatsapp-bot` |
| Log files | `whatsapp-bot/logs/` (rotated daily, 7 kept) | same |
| Status | `docker compose ps` | `pm2 status` |
| Restart | `docker compose restart` | `pm2 restart whatsapp-bot` |
| Stop | `docker compose down` | `pm2 stop whatsapp-bot` |
| Usage today | send `/status` to yourself in WhatsApp | same |

**Updating** (after you pushed changes, or to get new features):
```bash
cd ~/open-cnc-for-all/whatsapp-bot
git pull
docker compose up -d --build                       # Docker
# or:  npm ci && npm run build && pm2 restart whatsapp-bot   # PM2
```
Your login (`data/auth`), database and `.env` are untouched by updates.
Editing `personality.md` or `personas/` needs **no restart**.

**Backup** (optional): copy `whatsapp-bot/data/` somewhere safe. It holds the WhatsApp session and the scores.

### A10. Things that can go wrong
- **Logged out** (`LOGGED OUT` in the logs). The bot parks the dead login and waits. Restart it (`docker compose restart` / `pm2 restart whatsapp-bot`)
  and enter the new pairing code. For a phone notification when this happens, set `ALERT_WEBHOOK_URL=https://ntfy.sh/<long-random-name>`
  and subscribe to that topic in the free **ntfy** app. The bot also messages you privately as soon as it's back.
- **Oracle reclaimed an idle instance.** Oracle may reclaim Always Free VMs that look idle for a long time. A chat bot uses very little CPU.
  If it happens, recreate the VM, `git clone` again, and restore `data/` from your backup (or re-pair).
- **Disk full.** Logs are capped (Docker: 3×10 MB; files: 7×10 MB). Check with `df -h`.

---

## B. Windows PC fallback (PM2 + auto-start)

Good for testing, or if Oracle doesn't work out. The bot runs only while the PC is on and awake.

### W1. Install
1. **Node.js 22 LTS**: [nodejs.org](https://nodejs.org) → Windows Installer (.msi). Accept the defaults
   (tick *"Automatically install the necessary tools"* if offered; it helps if a native module needs compiling).
2. **Git**: [git-scm.com](https://git-scm.com/download/win), defaults are fine.
3. Open **PowerShell** and run:
```powershell
npm i -g pm2
cd $HOME
git clone https://github.com/<you>/open-cnc-for-all.git
cd open-cnc-for-all\whatsapp-bot
npm ci
npm run build
copy .env.example .env
notepad .env        # fill in GEMINI_API_KEY and ADMIN_NUMBER, save
```

### W2. Test, then pair
```powershell
npm run cli                          # fake chat first: type  dana: !בוט היי   then :quit
pm2 start ecosystem.config.cjs
pm2 logs whatsapp-bot                # PAIRING CODE appears → enter it on your phone; Ctrl+C to stop watching
pm2 save                             # remember this process list
```

### W3. Auto-start when you log in
PM2 on Windows has no built-in boot service, so use **Task Scheduler** with the included script:
1. Press **Win**, type **Task Scheduler**, open it → **Create Task…** (not "Basic").
2. **General:** Name `WhatsApp bot`. Choose *Run only when user is logged on*.
3. **Triggers → New:** *At log on* → your user → OK.
4. **Actions → New:** *Start a program* → Browse → `C:\Users\<you>\open-cnc-for-all\whatsapp-bot\scripts\windows-autostart.bat` → OK.
5. **Conditions:** untick *Start the task only if the computer is on AC power*.
6. OK. Test it: right-click the task → **Run**, then `pm2 status` should show `online`.

Also: **Settings → System → Power → Screen and sleep → "When plugged in, put my device to sleep after: Never"**.
A sleeping PC means a sleeping bot.

### W4. Day-to-day
```powershell
pm2 logs whatsapp-bot          # live logs  (files also in whatsapp-bot\logs\)
pm2 restart whatsapp-bot
pm2 stop whatsapp-bot
# update:
cd $HOME\open-cnc-for-all\whatsapp-bot; git pull; npm ci; npm run build; pm2 restart whatsapp-bot
```

> ⚠️ Run the bot in **one place only**. If it runs on the PC *and* on Oracle with the same `data/auth`, WhatsApp
> kicks one of them ("session replaced"). To move, stop it on one side first.
