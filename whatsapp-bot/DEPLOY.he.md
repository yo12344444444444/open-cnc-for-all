# 🚀 להריץ את הבוט 24/7, בחינם

🇬🇧 [English version](DEPLOY.md)

יש שתי אפשרויות:

- **א. שרת חינמי ב-Oracle Cloud ("Always Free") (מומלץ).** שרת לינוקס קטן בענן שדולק 24/7 ועולה 0 שקל.
- **ב. המחשב שלכם עם Windows (גיבוי).** עובד כל עוד המחשב דלוק. משתמש ב-PM2 ועולה אוטומטית כשנכנסים למשתמש.

> לפני שמתחילים: תוודאו ש-`npm run cli` עובד אצלכם על המחשב, ושקראתם את **אזהרת סכנת החסימה**
> ב-[README.he.md](README.he.md).

```mermaid
flowchart TD
    S["רוצים שהבוט ירוץ 24/7"] --> Q{"יש לכם כרטיס אשראי או דביט לאימות?"}
    Q -- "כן" --> O["א. Oracle Cloud Always Free"]
    Q -- "לא" --> W["ב. המחשב עם Windows (PM2 + Task Scheduler)"]
    O --> V{"נוצר שרת ARM מסוג A1.Flex?"}
    V -- "כן" --> DK["התקנה עם Docker (A7-A)"]
    V -- "Out of capacity" --> R["מנסים AD אחר או שוב מאוחר יותר"]
    R --> V
    V -- "לא מצליח בכלל" --> MI["שרת AMD micro חינמי, 1GB RAM"]
    MI --> PM["התקנה עם PM2 + swap (A7-B)"]
    DK --> P["קוד צימוד בלוגים, מקלידים בטלפון"]
    PM --> P
    W --> P
    P --> G["שולחים /groups, ממלאים ALLOWED_GROUPS, מפעילים מחדש"]
```

---

## א. Oracle Cloud Always Free (ARM, Ubuntu)

### A1. פותחים חשבון
1. נכנסים ל-**[cloud.oracle.com/free](https://www.oracle.com/cloud/free/)** ← *Start for free*.
2. ממלאים פרטים אמיתיים. **חובה כרטיס אשראי או דביט לאימות זהות**. על משאבי Always Free לא מחייבים.
   כרטיסים נטענים (פרי-פייד) או וירטואליים נדחים הרבה פעמים.
3. **Home region (אזור הבית):** תבחרו אזור קרוב (למשל *Israel Central (Jerusalem)* או *Germany Central (Frankfurt)*).
   ⚠️ **אי אפשר לשנות את זה אחר כך**, והזמינות של שרתי ARM חינמיים תלויה באזור. פרנקפורט, אמסטרדם וירושלים הן בחירות נפוצות.
4. מחכים למייל "your account is ready" (דקות, לפעמים כמה שעות).

> תישארו בסוג החשבון **Free Tier**. אל תלחצו על "Upgrade to Pay As You Go" אלא אם אתם מבינים
> שמשאבים מעבר למגבלות החינמיות יחויבו מאותו רגע.

### A2. בודקים את המגבלות החינמיות העדכניות
Oracle שינתה ב-2026 את ההקצאה החינמית של שרתי ARM. לפי דיווחים, היא ירדה מ-4 OCPU / 24 GB ל-**2 OCPU / 12 GB**
בסך הכול, וחלק מהשרתים שהיו גדולים מהמגבלה החדשה הושבתו. לפני שיוצרים משהו, תפתחו את
**[Always Free Resources](https://docs.oracle.com/en-us/iaas/Content/FreeTier/resourceref.htm)** ותבדקו מה המגבלה הנוכחית של
`VM.Standard.A1.Flex`. **הבוט צריך הרבה פחות**: 1 OCPU ו-6 GB זה יותר ממספיק (הוא משתמש בערך ב-200 עד 400 MB זיכרון).

### A3. יוצרים את השרת (VM)
1. בקונסולה (תפריט ☰) ← **Compute ← Instances ← Create instance**.
2. **Name:** `whatsapp-bot`.
3. **Image and shape ← Edit:**
   - Image: **Canonical Ubuntu 24.04** (הרגיל, *לא* "Minimal" ולא זה של GPU). גרסת `aarch64` ל-ARM נבחרת אוטומטית.
   - Shape: **Change shape ← Ampere ← VM.Standard.A1.Flex** ← **1 OCPU, 6 GB memory**.
     תחפשו את התגית **"Always Free-eligible"**. אם היא לא מופיעה, חרגתם מהמגבלה.
4. **Networking:** משאירים את ברירות המחדל (VCN חדש, subnet ציבורי, **assign a public IPv4 address = yes**).
5. **Add SSH keys ← Generate a key pair for me ← Save private key** (יורד קובץ `.key`). **תשמרו על הקובץ הזה.**
   זו הדרך היחידה להיכנס לשרת.
6. **Boot volume:** משאירים את ברירת המחדל (בערך 47 GB, בחינם).
7. **Create.** אחרי דקה-שתיים הסטטוס הופך לירוק **RUNNING**. מעתיקים את ה-**Public IP address**.

#### "Out of capacity for shape VM.Standard.A1.Flex"
זה קורה הרבה. שרתי ARM חינמיים נגמרים בכל אזור. מה אפשר לעשות:
- לנסות **Availability Domain אחר** (התפריט AD-1/2/3 תחת "Placement"), אם יש באזור שלכם כמה.
- **לנסות שוב אחר כך.** מקום מתפנה כל הזמן; מוקדם בבוקר או מאוחר בלילה עובד הרבה פעמים. ניסיון מדי פעם במשך יום-יומיים בדרך כלל מצליח.
- **להשתמש בשרת AMD micro החינמי במקום**: shape בשם **VM.Standard.E2.1.Micro** (AMD, 1/8 OCPU, 1 GB RAM, Always Free).
  הבוט רץ עליו בסדר גמור. רק תשתמשו ב-**דרך PM2 (A7-B)** ולא בבניית Docker, ותוסיפו swap (A5), כי 1 GB זיכרון זה צפוף לקומפילציה.

### A4. מתחברים ב-SSH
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
במקום `<PUBLIC_IP>` שמים את הכתובת שהעתקתם ב-A3. בפעם הראשונה מקלידים `yes`. אתם בפנים כשהשורה בטרמינל נראית כך: `ubuntu@whatsapp-bot:~$`.

### A5. מכינים את השרת
```bash
sudo apt update && sudo apt -y upgrade
sudo apt -y install git ca-certificates curl
sudo timedatectl set-timezone Asia/Jerusalem

# 2 GB swap: a safety net (required on the 1 GB AMD micro VM)
sudo fallocate -l 2G /swapfile && sudo chmod 600 /swapfile && sudo mkswap /swapfile && sudo swapon /swapfile
echo '/swapfile none swap sw 0 0' | sudo tee -a /etc/fstab
```
ה-swap הוא "זיכרון חירום" על הדיסק. בשרת ה-ARM הוא רשת ביטחון, ובשרת ה-AMD micro (1 GB) הוא חובה.

### A6. חומת אש (Firewall)
הבוט רק **יוצא** החוצה (לוואטסאפ ולגוגל). הוא **לא צריך אף פורט פתוח**. תשאירו את השרת נעול:
- בקונסולה של Oracle, ה-security list שמוגדר כברירת מחדל מאפשר להיכנס רק ב-SSH (פורט 22). **תשאירו ככה.** אל תוסיפו חוקים.
- בתוך השרת, אימג'ים של Ubuntu מ-Oracle מגיעים עם חוקי `iptables` שחוסמים הכול חוץ מ-SSH. אל תיגעו בהם.
  (לא צריך להתקין שרת ווב או לפתוח פורטים בשביל הבוט הזה.)
- רשות: `sudo apt -y install unattended-upgrades` דואג שעדכוני אבטחה יותקנו לבד (הרבה פעמים זה כבר פעיל).

### A7. התקנה והרצה: בוחרים דרך **אחת**

#### A7-A. Docker (מומלץ בשרת ה-ARM)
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
בעורך `nano`: ממלאים `GEMINI_API_KEY` ו-`ADMIN_NUMBER`, שומרים עם `Ctrl+O` ואז `Enter`, ויוצאים עם `Ctrl+X`.

בטלפון:

> 📱 **מה רואים בטלפון:** וואטסאפ ← **הגדרות** ← **מכשירים מקושרים** ← **קישור מכשיר** ← (נפתחת מצלמה לסריקת QR, לא סורקים)
> ← לוחצים למטה על **קישור באמצעות מספר טלפון** ← מקלידים את קוד הצימוד מהלוגים.

כשמופיע בלוג `✅ connected to WhatsApp`, לוחצים **Ctrl+C**. זה רק מפסיק *להציג* את הלוגים; הבוט ממשיך לרוץ.

ההגדרה `restart: unless-stopped` מחזירה את הבוט לחיים אחרי קריסה ואחרי הפעלה מחדש של השרת.

#### A7-B. PM2 (בלי Docker; משתמשים בזה בשרת ה-AMD עם 1 GB)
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
שימו לב לשורה האחרונה: `pm2 startup` מדפיס פקודה אחת שמתחילה ב-`sudo`. מעתיקים אותה, מדביקים ומריצים, וככה הבוט יעלה לבד אחרי כל הפעלה מחדש של השרת.

### A8. הפעלה ראשונה בוואטסאפ
1. פותחים בטלפון את הצ'אט **"הודעה לעצמי"** ושולחים `/groups`. הבוט עונה עם כל הקבוצות וה-ID של כל אחת.
2. שמים את ה-ID של קבוצת הניסיון ב-`.env` ← `ALLOWED_GROUPS=…@g.us`.
3. מפעילים מחדש: `docker compose up -d` (ב-Docker) או `pm2 restart whatsapp-bot` (ב-PM2).
4. בקבוצת הניסיון כותבים: `!בוט מה קורה`. 🎉
5. מספרים לקבוצה שיש בוט (יש הודעה מוכנה ב-[README.he.md](README.he.md#-הודעה-מוכנה-לקבוצה)).

### A9. יום-יום
| | Docker | PM2 |
|---|---|---|
| לוגים חיים | `docker compose logs -f --tail 100` | `pm2 logs whatsapp-bot` |
| קבצי לוג | `whatsapp-bot/logs/` (מתחלפים כל יום, נשמרים 7) | אותו דבר |
| סטטוס | `docker compose ps` | `pm2 status` |
| הפעלה מחדש | `docker compose restart` | `pm2 restart whatsapp-bot` |
| עצירה | `docker compose down` | `pm2 stop whatsapp-bot` |
| שימוש היום | שולחים `/status` לעצמכם בוואטסאפ | אותו דבר |

**עדכון** (אחרי שדחפתם שינויים, או כדי לקבל פיצ'רים חדשים):
```bash
cd ~/open-cnc-for-all/whatsapp-bot
git pull
docker compose up -d --build                       # Docker
# or:  npm ci && npm run build && pm2 restart whatsapp-bot   # PM2
```
ההתחברות (`data/auth`), מסד הנתונים וה-`.env` לא נפגעים מעדכונים.
עריכה של `personality.md` או `personas/` **לא** דורשת הפעלה מחדש.

**גיבוי** (רשות): תעתיקו את `whatsapp-bot/data/` למקום בטוח. יש שם את ההתחברות לוואטסאפ ואת טבלת הניקוד.

### A10. מה יכול להשתבש
- **התנתקות** (`LOGGED OUT` בלוגים). הבוט מעביר הצידה את ההתחברות המתה ומחכה. מפעילים אותו מחדש (`docker compose restart` / `pm2 restart whatsapp-bot`)
  ומקלידים את קוד הצימוד החדש. רוצים התראה לטלפון כשזה קורה? הגדירו `ALERT_WEBHOOK_URL=https://ntfy.sh/<long-random-name>`
  ותירשמו לאותו topic באפליקציה החינמית **ntfy**. הבוט גם שולח לכם הודעה פרטית ברגע שהוא חוזר.
- **Oracle לקחה בחזרה שרת "רדום".** Oracle עלולה לקחת בחזרה שרתי Always Free שנראים לא פעילים הרבה זמן. בוט צ'אט משתמש במעט מאוד מעבד.
  אם זה קורה, יוצרים שרת חדש, עושים `git clone` שוב, ומשחזרים את `data/` מהגיבוי (או מצמדים מחדש).
- **הדיסק מלא.** הלוגים מוגבלים בגודל (Docker: 3×10 MB; קבצים: 7×10 MB). בודקים עם `df -h`.

---

## ב. גיבוי: המחשב עם Windows (PM2 + הפעלה אוטומטית)

מתאים לבדיקות, או אם Oracle לא הסתדר. הבוט רץ רק כשהמחשב דלוק וער.

### W1. התקנה
1. **Node.js 22 LTS**: [nodejs.org](https://nodejs.org) ← Windows Installer (`.msi`). מאשרים את ברירות המחדל
   (אם מציעים *"Automatically install the necessary tools"*, תסמנו; זה עוזר אם צריך לקמפל מודול native).
2. **Git**: [git-scm.com](https://git-scm.com/download/win), ברירות המחדל בסדר.
3. פותחים **PowerShell** ומריצים:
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

### W2. בודקים, ואז מצמדים
```powershell
npm run cli                          # fake chat first: type  dana: !בוט היי   then :quit
pm2 start ecosystem.config.cjs
pm2 logs whatsapp-bot                # PAIRING CODE appears → enter it on your phone; Ctrl+C to stop watching
pm2 save                             # remember this process list
```
את הקוד מקלידים בטלפון בדיוק כמו ב-A7-A: **הגדרות ← מכשירים מקושרים ← קישור מכשיר ← קישור באמצעות מספר טלפון**.

### W3. הפעלה אוטומטית כשנכנסים למשתמש
ל-PM2 ב-Windows אין שירות הפעלה מובנה, אז משתמשים ב-**Task Scheduler** (מתזמן המשימות) עם הסקריפט שמגיע עם הפרויקט:
1. לוחצים על **Win**, מקלידים **Task Scheduler** ופותחים ← **Create Task…** (לא "Basic").
2. **General:** בשם כותבים `WhatsApp bot`. בוחרים *Run only when user is logged on*.
3. **Triggers ← New:** *At log on* ← המשתמש שלכם ← OK.
4. **Actions ← New:** *Start a program* ← Browse ← `C:\Users\<you>\open-cnc-for-all\whatsapp-bot\scripts\windows-autostart.bat` ← OK.
5. **Conditions:** מורידים את הסימון מ-*Start the task only if the computer is on AC power*.
6. OK. בודקים: קליק ימני על המשימה ← **Run**, ואז `pm2 status` אמור להראות `online`.

ועוד דבר: **Settings ← System ← Power ← Screen and sleep ← "When plugged in, put my device to sleep after: Never"**
(בעברית: **הגדרות ← מערכת ← צריכת חשמל ← מסך ושינה**, ובוחרים **אף פעם**).
מחשב ישן = בוט ישן.

### W4. יום-יום
```powershell
pm2 logs whatsapp-bot          # live logs  (files also in whatsapp-bot\logs\)
pm2 restart whatsapp-bot
pm2 stop whatsapp-bot
# update:
cd $HOME\open-cnc-for-all\whatsapp-bot; git pull; npm ci; npm run build; pm2 restart whatsapp-bot
```

> ⚠️ תריצו את הבוט **במקום אחד בלבד**. אם הוא רץ גם על המחשב *וגם* על Oracle עם אותה תיקיית `data/auth`, וואטסאפ
> תעיף אחד מהם (`session replaced`). רוצים לעבור? קודם עוצרים אותו בצד אחד.
