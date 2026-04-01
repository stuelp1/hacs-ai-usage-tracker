"""Constants for AI Usage Tracker.

Provider-specific URLs and credentials belong in the provider files
under providers/<name>.py – not here.
"""

DOMAIN = "ai_usage_tracker"

# Config entry data keys
CONF_PROVIDER        = "provider"
CONF_API_KEY         = "api_key"
CONF_TRACKED_MODELS  = "tracked_models"

# Update interval in seconds (default: 5 minutes)
DEFAULT_UPDATE_INTERVAL = 300
