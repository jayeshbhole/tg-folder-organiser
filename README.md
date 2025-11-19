# Telegram Folder Organizer

Automatically organizes Telegram groups into folders based on title keywords using MTProto API.

## Setup

1. **Get Telegram API credentials:**
   - Go to https://my.telegram.org
   - Login with your phone number
   - Create a new application to get `api_id` and `api_hash`

2. **Create configuration file:**
   ```bash
   cp config.json.example config.json
   ```

3. **Edit config.json with your credentials:**
   ```json
   {
     "telegram": {
       "api_id": "YOUR_API_ID",
       "api_hash": "YOUR_API_HASH", 
       "phone": "+1234567890"
     },
     "categories": {
       "Work": ["work", "office", "company"],
       "Personal": ["personal", "family", "friends"],
       "Tech": ["tech", "programming", "dev", "code"]
     },
     "settings": {
       "min_confidence": 0.1
     }
   }
   ```

4. **Install dependencies:**
   ```bash
   python3 -m venv ./pyenv
   source ./pyenv/bin/activate
   pip install telethon
   ```

5. **Run the organizer:**
   ```bash
   python3 tg.py
   ```

## Configuration

### Categories
Define your categorization rules in the `categories` section. Each category can have multiple keywords that will be matched against group titles (case-insensitive).

### Settings
- `min_confidence`: Minimum match confidence (0.0 to 1.0) required to categorize a group

## Usage

The script will:
1. Connect to Telegram using your credentials
2. Fetch all your groups and channels  
3. Categorize them based on title keywords
4. Show you a preview of changes (dry run)
5. Ask for confirmation before applying changes
6. Create folders and organize groups automatically

## Security

- Never commit your `config.json` file with real credentials
- The `config.json` file is already in `.gitignore`
- Use the `config.json.example` as a template