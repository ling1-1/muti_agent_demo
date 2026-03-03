import re

with open('src/agents/developer.py', 'r', encoding='utf-8') as f:
    lines = f.readlines()

# Find and fix lines 441-443 (0-indexed: 440-442)
# These lines should be combined into one proper line
if len(lines) > 443:
    # Check if lines 440-442 are the problematic ones
    combined = ''.join(lines[440:443])
    print(f"Combined content: {repr(combined)}")
    
    # Check if it matches the broken pattern
    if "json_str = json_str.replace('" in combined:
        # Replace the three broken lines with one correct line
        fixed_line = "                    json_str = json_str.replace('\\\\n', '\\n').replace('\\\\t', '\\t').replace('\\\\\\\\', '\\\\\\\\')\n"
        lines = lines[:440] + [fixed_line] + lines[443:]
        
        with open('src/agents/developer.py', 'w', encoding='utf-8') as f:
            f.writelines(lines)
        print('Fixed broken lines 441-443')
    else:
        print('Lines do not match expected pattern')
else:
    print('File too short')