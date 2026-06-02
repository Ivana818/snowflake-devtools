"""Download files from Snowflake workspace to local directory while preserving structure

Usage:
    1. Fill in your Snowflake connection details below
    2. Set target_dir (where files will be downloaded)
    3. Set workspace_base (full snow:// path to your workspace folder)
    4. Run: python stage_sync.py

Example workspace_base:
    snow://workspace/USER$.PUBLIC.\"personal\"/versions/live/testing-folder

WARNING: Never commit this file with real credentials to git
         Add to .gitignore or use environment variables
"""

import tempfile
import shutil
import os
import snowflake.connector

# ===== CONFIGURATION - FILL THESE IN =====
conn = snowflake.connector.connect(
    account='<account_identifier>',      # e.g., 'abcdefg.xy12345'
    user='<username>',                   # e.g., 'MYUSER'
    password='<password>',               # WARNING: Never commit real passwords
    warehouse='<warehouse_name>'         # e.g., 'COMPUTE_WH'
)

cursor = conn.cursor()

# Local target directory where files will be downloaded
target_dir = '<target_directory_path>'  # e.g., './new_folder'
os.makedirs(target_dir, exist_ok=True)

# Full Snowflake workspace path (copy from Snowsight workspace URI)
workspace_base = 'snow://workspace/<database>.<schema>."<workspace_name>"/versions/live/<folder>'
# Example: 'snow://workspace/USER$.PUBLIC."testing"/versions/live/testing-folder'
# ==========================================

print(f"Target directory: {target_dir}")
print(f"Workspace path: {workspace_base}\n")

try:
    # create temp directory for downloads
    temp_dir = tempfile.mkdtemp()
    temp_path = temp_dir.replace('\\', '/')
    
    print("Step 1: Listing all files in workspace...")
    cursor.execute(f"LIST '{workspace_base}' PATTERN='.*'")
    files = cursor.fetchall()
    
    print(f"Found {len(files)} items\n")
    
    # group files by directory
    file_map = {}
    for file_info in files:
        full_path = file_info[0]  # LIST returns: versions/live/testing-folder/file.txt
        
        # Extract relative path from LIST result
        # LIST returns paths like: versions/live/testing-folder/README.md
        # We need to extract: README.md (or subfolder/file.txt)
        
        # Get the folder name from workspace_base (last component after /live/)
        workspace_folder = workspace_base.split('/versions/live/')[-1].rstrip('/')
        
        # Check if folder name is in the LIST result path
        if f"/{workspace_folder}/" in full_path:
            # Extract everything after the folder name
            rel_path = full_path.split(f"/{workspace_folder}/", 1)[1]
        elif full_path.endswith(f"/{workspace_folder}"):
            # It's the folder itself, skip
            continue
        else:
            # Fallback: use the part after 'versions/live/'
            rel_path = full_path.split('/versions/live/')[-1]
            # Remove the workspace folder prefix if present
            if rel_path.startswith(workspace_folder + '/'):
                rel_path = rel_path[len(workspace_folder) + 1:]
        
        # get directory and filename
        if '/' in rel_path:
            dir_path = '/'.join(rel_path.split('/')[:-1])
            filename = rel_path.split('/')[-1]
        else:
            dir_path = ''
            filename = rel_path
        
        file_map[rel_path] = {
            'workspace_path': full_path,
            'dir': dir_path,
            'filename': filename
        }
    
    print("Step 2: Creating directory structure...")
    for rel_path, info in file_map.items():
        if info['dir']:
            local_dir = os.path.join(target_dir, info['dir'])
            os.makedirs(local_dir, exist_ok=True)
            print(f"  Created: {info['dir']}/")
    
    print("\nStep 3: Downloading files...")
    
    for idx, (rel_path, info) in enumerate(file_map.items(), 1):
        # Use workspace_base + relative path
        workspace_file = f"{workspace_base.rstrip('/')}/{rel_path}"
        
        # Download to temp
        cursor.execute(f"GET '{workspace_file}' 'file://{temp_path}/'")
        
        # Find downloaded file in temp (might have .gz extension)
        temp_files = os.listdir(temp_dir)
        if temp_files:
            temp_file = os.path.join(temp_dir, temp_files[0])
            
            # Move to target location
            if info['dir']:
                target_file = os.path.join(target_dir, info['dir'], info['filename'])
            else:
                target_file = os.path.join(target_dir, info['filename'])
            
            shutil.move(temp_file, target_file)
            print(f"  [{idx}/{len(file_map)}] ✓ {rel_path}")
        
        # Clean temp dir for next file
        for f in os.listdir(temp_dir):
            os.remove(os.path.join(temp_dir, f))
    
    # Cleanup temp
    shutil.rmtree(temp_dir)
    
    print(f"\n{'='*60}")
    print(f"✓ Download complete!")
    print(f"Files saved to: {os.path.abspath(target_dir)}")
    print(f"Total files: {len(file_map)}")
    print(f"{'='*60}\n")
    
except Exception as e:
    print(f"\n❌ Error: {e}")
    import traceback
    traceback.print_exc()
    
finally:
    cursor.close()
    conn.close()
