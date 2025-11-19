"""
Telegram Folder Organizer
Automatically organizes Telegram groups into folders based on title keywords using MTProto API
"""

import asyncio
import re
import json
import os
from collections import defaultdict
from telethon import TelegramClient, functions, types
from telethon.tl.types import InputPeerChannel, InputPeerChat
import sys

# ============================================================================
# CONFIGURATION
# ============================================================================

def load_config(config_path='config.json'):
    """Load configuration from JSON file"""
    if not os.path.exists(config_path):
        raise FileNotFoundError(f"Configuration file '{config_path}' not found")
    
    with open(config_path, 'r') as f:
        config = json.load(f)
    
    return config

# Global configuration variables (will be loaded in main())
API_ID = None
API_HASH = None
PHONE = None
CATEGORIES = {}
MIN_CONFIDENCE = 0.1

# ============================================================================
# CORE FUNCTIONS
# ============================================================================

class TelegramFolderOrganizer:
    def __init__(self, api_id, api_hash, phone):
        self.api_id = api_id
        self.api_hash = api_hash
        self.phone = phone
        self.client = TelegramClient('session_name', api_id, api_hash)
        
    async def start(self):
        """Initialize and authenticate the client"""
        await self.client.start(phone=self.phone)
        print("✓ Successfully connected to Telegram")
        
    async def get_all_groups(self):
        """Fetch all groups and supergroups"""
        print("\n📋 Fetching all groups and channels...")
        dialogs = await self.client.get_dialogs()
        
        groups = []
        for dialog in dialogs:
            # Filter only groups, supergroups, and channels
            if dialog.is_group or dialog.is_channel:
                groups.append({
                    'id': dialog.id,
                    'title': dialog.title,
                    'entity': dialog.entity,
                    'dialog': dialog
                })
        
        print(f"✓ Found {len(groups)} groups/channels")
        return groups
    
    def categorize_group(self, title):
        """
        Categorize a group based on its title
        Returns: (category_name, confidence_score)
        """
        title_lower = title.lower()
        scores = defaultdict(int)
        
        # Count keyword matches for each category
        for category, keywords in CATEGORIES.items():
            for keyword in keywords:
                if keyword in title_lower:
                    # Weight longer keywords higher
                    weight = len(keyword) / 10.0 + 1.0
                    scores[category] += weight
        
        if not scores:
            return None, 0.0
        
        # Find best matching category
        best_category = max(scores, key=scores.get)
        max_score = scores[best_category]
        
        # Normalize confidence (simple heuristic)
        confidence = min(max_score / 5.0, 1.0)
        
        return best_category, confidence
    
    async def get_existing_folders(self):
        """Get all existing folder filters"""
        print("\n📁 Fetching existing folders...")
        result = await self.client(functions.messages.GetDialogFiltersRequest())
        
        folders = {}
        # DialogFilters object has a 'filters' attribute containing the list
        filters_list = result.filters if hasattr(result, 'filters') else result
        
        for filter_obj in filters_list:
            if isinstance(filter_obj, types.DialogFilter):
                # Extract title text from TextWithEntities object
                title = filter_obj.title
                if hasattr(title, 'text'):
                    title = title.text
                elif not isinstance(title, str):
                    title = str(title)
                
                folders[title] = {
                    'id': filter_obj.id,
                    'filter': filter_obj,
                    'included_peers': filter_obj.include_peers,
                    'title': title
                }
        
        print(f"✓ Found {len(folders)} existing folders")
        return folders
    
    async def create_folder(self, folder_name, folder_id=None):
        """Create a new folder filter"""
        print(f"Creating folder: {folder_name}")
        
        # Generate a unique ID if not provided
        if folder_id is None:
            # Get existing folders to find max ID
            result = await self.client(functions.messages.GetDialogFiltersRequest())
            filters_list = result.filters if hasattr(result, 'filters') else result
            
            if filters_list:
                max_id = max(f.id for f in filters_list if isinstance(f, types.DialogFilter))
                folder_id = max_id + 1
            else:
                folder_id = 2  # Start from 2 (0 is All, 1 is Archive)
        
        # Create TextWithEntities for title (required by newer Telegram API)
        title_entities = types.TextWithEntities(
            text=folder_name,
            entities=[]
        )
        
        # Create the dialog filter
        dialog_filter = types.DialogFilter(
            id=folder_id,
            title=title_entities,
            pinned_peers=[],
            include_peers=[],
            exclude_peers=[],
            emoticon=None,  # Optional emoji
            contacts=False,
            non_contacts=False,
            groups=False,
            broadcasts=False,
            bots=False,
            exclude_muted=False,
            exclude_read=False,
            exclude_archived=False
        )
        
        # Update the filter on server
        await self.client(functions.messages.UpdateDialogFilterRequest(
            id=folder_id,
            filter=dialog_filter
        ))
        
        print(f"✓ Created folder: {folder_name} (ID: {folder_id})")
        return folder_id
    
    async def create_folder_with_peer(self, folder_name, initial_group):
        """
        Create a new folder with an initial peer (required by Telegram)
        Telegram doesn't allow creating empty folders
        """
        print(f"Creating folder: {folder_name} (with initial group)")
        
        # Generate a unique folder ID
        result = await self.client(functions.messages.GetDialogFiltersRequest())
        filters_list = result.filters if hasattr(result, 'filters') else result
        
        if filters_list:
            max_id = max(f.id for f in filters_list if isinstance(f, types.DialogFilter))
            folder_id = max_id + 1
        else:
            folder_id = 2  # Start from 2 (0 is All, 1 is Archive)
        
        try:
            # Get the input peer for the initial group
            if hasattr(initial_group['entity'], 'access_hash'):
                if isinstance(initial_group['entity'], types.Channel):
                    input_peer = InputPeerChannel(
                        channel_id=initial_group['entity'].id,
                        access_hash=initial_group['entity'].access_hash
                    )
                else:
                    input_peer = await self.client.get_input_entity(initial_group['entity'])
            else:
                input_peer = await self.client.get_input_entity(initial_group['entity'])
            
            # Create TextWithEntities for title
            title_entities = types.TextWithEntities(
                text=folder_name,
                entities=[]
            )
            
            # Create the dialog filter with initial peer
            dialog_filter = types.DialogFilter(
                id=folder_id,
                title=title_entities,
                pinned_peers=[],
                include_peers=[input_peer],  # Include the first group
                exclude_peers=[],
                emoticon=None,
                contacts=False,
                non_contacts=False,
                groups=False,
                broadcasts=False,
                bots=False,
                exclude_muted=False,
                exclude_read=False,
                exclude_archived=False
            )
            
            # Update the filter on server
            await self.client(functions.messages.UpdateDialogFilterRequest(
                id=folder_id,
                filter=dialog_filter
            ))
            
            print(f"  ✓ Created folder: {folder_name} (ID: {folder_id})")
            print(f"    └─ Initial group: {initial_group['title'][:50]}")
            return folder_id
            
        except Exception as e:
            print(f"  ✗ Error creating folder '{folder_name}': {str(e)}")
            return None
    
    async def add_group_to_folder(self, group, folder_id):
        """Add a group to a specific folder"""
        try:
            # Get the input peer for the group
            if hasattr(group['entity'], 'access_hash'):
                if isinstance(group['entity'], types.Channel):
                    input_peer = InputPeerChannel(
                        channel_id=group['entity'].id,
                        access_hash=group['entity'].access_hash
                    )
                else:
                    input_peer = await self.client.get_input_entity(group['entity'])
            else:
                input_peer = await self.client.get_input_entity(group['entity'])
            
            # Get current folder filter
            result = await self.client(functions.messages.GetDialogFiltersRequest())
            filters_list = result.filters if hasattr(result, 'filters') else result
            target_filter = None
            
            for f in filters_list:
                if isinstance(f, types.DialogFilter) and f.id == folder_id:
                    target_filter = f
                    break
            
            if not target_filter:
                print(f"⚠ Folder ID {folder_id} not found")
                return False
            
            # Check if already in folder
            if input_peer in target_filter.include_peers:
                return True
            
            # Add to include_peers
            new_include_peers = list(target_filter.include_peers) + [input_peer]
            
            # Update the filter - preserve the title as TextWithEntities
            updated_filter = types.DialogFilter(
                id=target_filter.id,
                title=target_filter.title,  # Keep as TextWithEntities
                pinned_peers=target_filter.pinned_peers,
                include_peers=new_include_peers,
                exclude_peers=target_filter.exclude_peers,
                emoticon=target_filter.emoticon,
                contacts=target_filter.contacts,
                non_contacts=target_filter.non_contacts,
                groups=target_filter.groups,
                broadcasts=target_filter.broadcasts,
                bots=target_filter.bots,
                exclude_muted=target_filter.exclude_muted,
                exclude_read=target_filter.exclude_read,
                exclude_archived=target_filter.exclude_archived
            )
            
            await self.client(functions.messages.UpdateDialogFilterRequest(
                id=folder_id,
                filter=updated_filter
            ))
            
            return True
            
        except Exception as e:
            print(f"✗ Error adding group '{group['title']}': {str(e)}")
            return False
    
    async def organize_groups(self, dry_run=True):
        """
        Main function to organize all groups into folders
        
        Args:
            dry_run: If True, only print what would be done without making changes
        """
        print("\n" + "="*60)
        print("🚀 Starting Telegram Folder Organization")
        print("="*60)
        
        # Fetch all groups
        groups = await self.get_all_groups()
        
        if not groups:
            print("No groups found!")
            return
        
        # Categorize groups
        print("\n🔍 Categorizing groups...")
        categorized = defaultdict(list)
        uncategorized = []
        
        for group in groups:
            category, confidence = self.categorize_group(group['title'])
            
            if category and confidence >= MIN_CONFIDENCE:
                categorized[category].append({
                    'group': group,
                    'confidence': confidence
                })
            else:
                uncategorized.append(group)
        
        print(f"✓ Categorization complete!")
        print(f"\n📊 Summary:")
        print(f"  Categorized: {sum(len(v) for v in categorized.values())} groups")
        print(f"  Uncategorized: {len(uncategorized)} groups")
        
        # Show detailed breakdown grouped by category
        print(f"\n" + "="*70)
        print("📁 CATEGORIZED GROUPS BY FOLDER")
        print("="*70)
        
        for category in sorted(categorized.keys()):
            items = categorized[category]
            print(f"\n📂 {category} ({len(items)} groups)")
            print("-" * 70)
            
            # Sort by confidence (highest first)
            sorted_items = sorted(items, key=lambda x: x['confidence'], reverse=True)
            
            for idx, item in enumerate(sorted_items, 1):
                group = item['group']
                confidence = item['confidence']
                confidence_bar = "█" * int(confidence * 10)
                print(f"  {idx:2d}. {group['title'][:55]:<55} [{confidence_bar:<10}] {confidence:.2f}")
        
        # Show uncategorized groups
        if uncategorized:
            print(f"\n" + "="*70)
            print(f"❓ UNCATEGORIZED GROUPS ({len(uncategorized)} groups)")
            print("="*70)
            for idx, group in enumerate(uncategorized, 1):
                print(f"  {idx:2d}. {group['title'][:65]}")
        
        if dry_run:
            print("\n⚠ DRY RUN MODE - No changes made")
            print("Set dry_run=False to apply changes")
            return
        
        # Get existing folders
        existing_folders = await self.get_existing_folders()
        folder_ids = {}
        
        # Create folders with initial peers (Telegram requires at least one peer)
        print("\n📁 Creating/updating folders...")
        for category, items in categorized.items():
            if category in existing_folders:
                folder_ids[category] = existing_folders[category]['id']
                print(f"  ✓ Folder '{category}' already exists (ID: {folder_ids[category]})")
            else:
                # Create folder with first group as initial peer
                if items:
                    first_group = items[0]['group']
                    folder_id = await self.create_folder_with_peer(category, first_group)
                    if folder_id:
                        folder_ids[category] = folder_id
                        items = items[1:]  # Remove first item as it's already added
                        categorized[category] = items  # Update the list
        
        # Add remaining groups to folders
        print("\n📥 Adding groups to folders...")
        success_count = 0
        fail_count = 0
        
        for category, items in categorized.items():
            if category not in folder_ids:
                print(f"  ⚠ Skipping category '{category}' - no folder ID")
                continue
                
            folder_id = folder_ids[category]
            print(f"\n  Processing category: {category}")
            
            for item in items:
                group = item['group']
                success = await self.add_group_to_folder(group, folder_id)
                
                if success:
                    print(f"    ✓ Added: {group['title'][:50]}")
                    success_count += 1
                else:
                    print(f"    ✗ Failed: {group['title'][:50]}")
                    fail_count += 1
                
                # Rate limiting
                await asyncio.sleep(0.5)
        
        print(f"\n" + "="*60)
        print(f"✨ Organization Complete!")
        print(f"  Success: {success_count} groups")
        print(f"  Failed: {fail_count} groups")
        print(f"  Uncategorized: {len(uncategorized)} groups")
        print("="*60)
    
    async def close(self):
        """Close the client connection"""
        await self.client.disconnect()


# ============================================================================
# MAIN EXECUTION
# ============================================================================

async def main():
    """Main entry point"""
    
    global API_ID, API_HASH, PHONE, CATEGORIES, MIN_CONFIDENCE
    
    try:
        # Load configuration from file
        config = load_config()
        
        # Extract configuration values
        API_ID = config['telegram']['api_id']
        API_HASH = config['telegram']['api_hash']
        PHONE = config['telegram']['phone']
        CATEGORIES = config['categories']
        MIN_CONFIDENCE = config['settings']['min_confidence']
        
    except FileNotFoundError as e:
        print(f"⚠ ERROR: {e}")
        print("   Please create a config.json file with your Telegram API credentials")
        print("   See config.json.example for the required format")
        return
    except KeyError as e:
        print(f"⚠ ERROR: Missing configuration key: {e}")
        print("   Please check your config.json file format")
        return
    except json.JSONDecodeError as e:
        print(f"⚠ ERROR: Invalid JSON in config.json: {e}")
        return
    
    # Validate configuration
    if API_ID == 'YOUR_API_ID' or API_HASH == 'YOUR_API_HASH' or not API_ID or not API_HASH:
        print("⚠ ERROR: Please set your API_ID and API_HASH in config.json")
        print("   Get them from: https://my.telegram.org")
        return
    
    # Initialize organizer
    organizer = TelegramFolderOrganizer(API_ID, API_HASH, PHONE)
    
    try:
        # Connect to Telegram
        await organizer.start()
        
        # Run organization (dry run first)
        print("\n🔍 Running in DRY RUN mode first to show what would happen...")
        await organizer.organize_groups(dry_run=True)
        
        # Ask for confirmation
        print("\n" + "="*60)
        response = input("\nApply these changes? (yes/no): ").strip().lower()
        
        if response == 'yes':
            print("\n✓ Applying changes...")
            await organizer.organize_groups(dry_run=False)
        else:
            print("\n✗ Cancelled - no changes made")
    
    except Exception as e:
        print(f"\n✗ Error: {str(e)}")
        import traceback
        traceback.print_exc()
    
    finally:
        await organizer.close()


if __name__ == "__main__":
    # Run the async main function
    asyncio.run(main())