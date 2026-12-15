from src.pwa.design import BRAND_NAME, LOGO_WORDMARK, SCREENS, SLOGAN, TOKENS, screens_for
def test_brand_official():
    assert BRAND_NAME=="Pergunta aí" and "seus dados" in SLOGAN
    assert LOGO_WORDMARK[0][0]=="Pergunta" and LOGO_WORDMARK[1][0]=="aí"
def test_tokens_valid_accessible():
    assert TOKENS.validate()==[] and TOKENS.background=="#0b1220"
    assert TOKENS.min_touch_target_px>=44 and TOKENS.reduced_motion
    assert "#2dd4bf" in TOKENS.gradient_brand and TOKENS.css_variables()["--pa-accent-blue"]=="#38bdf8"
def test_screens_cover_both_clients():
    assert len(screens_for("pwa"))==3 and len(screens_for("on_premise"))==3
    assert all(s.validate()==[] and s.example_data_labelled for s in SCREENS)
    keys={s.key for s in SCREENS}; assert {"pwa_login","pwa_home","pwa_answer","pc_login","pc_panel","pc_upload_plan"}==keys
def test_no_invented_price():
    assert all("preco" not in " ".join(s.elements) or "sem_preco_inventado" in " ".join(s.elements) for s in SCREENS)
