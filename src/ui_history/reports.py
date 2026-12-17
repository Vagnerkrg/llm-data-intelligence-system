from .catalog import FRONTEND_FILES,VIEW_STATES
from .platform import UiHistoryPlatform
def summary_report(platform):return platform.summary()
def catalog_report():return {"view_states":list(VIEW_STATES),"frontend_files":list(FRONTEND_FILES),"cost":0.0}
