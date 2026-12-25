"""
FILE PURPOSE: Admin blueprint — P6 adds the Settings screen (TDR v2 §5).

PROMPT FOR LLM IMPLEMENTATION:
1. Keep everything from P3-P5 and the guard.
2. GET/POST /admin/settings: load SiteSettings.get_singleton(); pre-fill
   SettingsForm; on valid POST update the singleton: hero fields; new hero
   images saved with services.uploads (subfolder "covers") and appended to
   hero_images as {"path","alt"} objects (require alt text per image like
   project galleries — add an alt field list); footer_social_links dict
   from the four URL fields; seo defaults (og image via uploads);
   stats_override = {"total_groups", "total_members", "total_projects"} or
   None. Set updated_at, commit, flash "Settings saved.", redirect back.
3. Only one SiteSettings row ever exists — never create a second.
4. Do not add coder or application settings yet (P7/P8).

DEBUGGING:
# print(f"[DEBUG] settings saved override={bool(settings.stats_override)}")

OFFLINE DOCKER TEST CASES:
- Anonymous access redirects to login.
- Saving settings twice leaves exactly one site_settings row.
- Saving with override_stats makes the Home counters show the override.
- A hero image without alt text is rejected.
"""
