from launch_pulse.sentiment import Scorer, clean, label


def test_domain_lexicon_neutralises_gta_vocabulary_and_slang():
    plain, tuned = Scorer(), Scorer([("kill", 0.0), ("crime", 0.0), ("sick", 2.0)])
    text = "you can kill and do crime in this sick open world"
    assert plain.score(text)[0] < tuned.score(text)[0]
    assert tuned.score(text)[1] == "positive"


def test_non_english_and_empty_are_not_scored():
    s = Scorer()
    assert s.score("este juego es increíble", "es") is None
    assert s.score("   ", None) is None
    assert s.score("great game", "un") is not None


def test_clean_and_band():
    assert clean("love it #GTA6 @user https://x.y/z") == "love it GTA6 user"
    assert label(0.29) == "neutral" and label(0.3) == "positive" and label(-0.3) == "negative"
