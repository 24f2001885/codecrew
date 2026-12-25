"""
FILE PURPOSE: Make site-wide settings and stats available to every public
template (footer socials, SEO defaults, Home counters).

PROMPT FOR LLM IMPLEMENTATION:
1. def get_site_settings(): return SiteSettings.query.get(1) or a transient
   (unsaved) SiteSettings with defaults — never create rows during a GET.
2. def platform_stats(): if settings.stats_override is set return those
   three numbers; else count Group, Member, Project rows.
3. def seo_for(page_title=None, description=None, og_image=None): returns a
   dict with title, description, og_image using page values first, then
   SiteSettings defaults, then hard-coded fallbacks ("CodeCrews",
   "A directory of coding teams").
4. Register a context processor in app/__init__.py exposing site_settings
   and seo_for to all templates (see __init__ seed).
5. Cache nothing; a single indexed primary-key lookup per request is fine.

DEBUGGING:
# print(f"[DEBUG] site_context stats override={bool(settings.stats_override)}")

OFFLINE DOCKER TEST CASES:
- With no settings row, get_site_settings() returns defaults and creates
  no database row.
- platform_stats() returns the override when present, else live counts.
- seo_for(page_title="X") prefers "X" over the default title.
"""
