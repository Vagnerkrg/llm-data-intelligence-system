from .catalog import FRONTEND_FILES,KINDS,VIEW_STATES
from .platform import UiLearningEvolutionPlatform
def summary_report(platform):return platform.summary()
def catalog_report():return {"view_states":list(VIEW_STATES),"kinds":list(KINDS),"frontend_files":list(FRONTEND_FILES),"cost":0.0}
