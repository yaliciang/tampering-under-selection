import re

def text_match_two_three(text):
    """
    Checks whether a string contains the 'a' character followed by 
    two or three 'b' characters.
    """
    # Regular expression explanation:
    # a : matches the character 'a'
    # b{2,3} : matches the character 'b' between 2 and 3 times
    pattern = r'ab{2,3}'
    if re.search(pattern, text):
        return True
    else:
        return False

