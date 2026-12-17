from .catalog import FRONTEND_LAYERS,TEST_FILES
from .platform import UiIntegrationPlatform
def summary_report(platform):return platform.summary()
def catalog_report():return {"frontend_layers":list(FRONTEND_LAYERS),"test_files":list(TEST_FILES),"cost":0.0}
