"""
FILE PURPOSE: P6 tests — automated accessibility basics (PDR §6, Design
Plan §8).

PROMPT FOR LLM IMPLEMENTATION:
1. For Home, /groups, a group page, /members, /request-project, the admin
   login and the admin groups list: parse the HTML and assert every <img>
   has a non-empty alt (decorative images use alt="" explicitly and are
   whitelisted in the test).
2. Every button or link that contains only an icon has an aria-label.
3. Every form control has an associated label or aria-label.
4. A skip link exists on public pages; <main id="main-content"> exists.
5. The page <title> is unique per page type.

DEBUGGING:
# print("[DEBUG] running accessibility tests")

OFFLINE DOCKER TEST CASES:
- All pass offline using BeautifulSoup-free parsing (html.parser from the
  standard library) so no new dependency is needed.
"""
