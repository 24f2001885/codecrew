"""
FILE PURPOSE: Admin Site Settings form (PDR §5.8).

PROMPT FOR LLM IMPLEMENTATION:
1. class SettingsForm(FlaskForm): hero_headline (Optional, max 200);
   hero_subheadline (Optional, max 300); hero_cta_text (Optional, max 80);
   hero_images (MultipleFileField, Optional, image extensions);
   github_url, twitter_url, linkedin_url, instagram_url (URLField,
   Optional) for footer_social_links; seo_default_title (max 200);
   seo_default_description (max 300); seo_default_og_image (FileField,
   Optional); override_stats (BooleanField); stats_groups, stats_members,
   stats_projects (IntegerField, Optional, NumberRange min 0); submit.
2. Custom validate(): when override_stats is checked all three numbers are
   required; when unchecked the numbers are ignored and stats_override is
   stored as NULL.
3. P7/P8 add two more fields later (coder_applications_open,
   auto_send_domain_alerts) — leave a comment, do not add them now.

DEBUGGING:
# print(f"[DEBUG] SettingsForm override_stats={self.override_stats.data}")

OFFLINE DOCKER TEST CASES:
- Checking override_stats with a missing number fails validation.
- Unchecking it clears the stored override.
- A bad URL in a social field fails validation.
"""
