import pytest
from src.pipeline.debate_swarm import JudgeAgent, DebateResultSchema

def test_debate_swarm_no_hallucination():
    """Test AC4: XAI Output chuẩn, giải thích chứa đúng các con số thực tế"""
    agent = JudgeAgent()
    probas = {"m1_match2": 0.8, "m2_match2": 0.1}
    features = {"gan_a": 10.5, "freq_7": 2.0}
    
    # Ở đây mock function trả về string chứa 10.5 và 2.0
    result = agent.debate_signals(probas, features, divergence=0.5)
    
    assert result.is_hallucinated is False
    assert "10.5" in result.xai_explanation
    assert "2.0" in result.xai_explanation

def test_debate_swarm_detects_hallucination(mocker):
    """Test AC3: Grounding check phát hiện LLM bịa ra số liệu"""
    agent = JudgeAgent()
    
    # Mock LLM trả về số liệu bịa đặt (e.g 99.9) không có trong features
    mocker.patch.object(agent, 'debate_signals', return_value=DebateResultSchema(
        original_probas={"m1": 0.8},
        divergence_score=0.5,
        xai_explanation="Tôi đoán số này vì Feature X là 99.9",
        is_hallucinated=False
    ))
    
    # Actually we want to test _check_grounding natively
    features = {"gan_a": 10.5, "freq_7": 2.0}
    hallucinated_text = "Tôi đoán số này vì Feature X là 99.9"
    
    is_grounded = agent._check_grounding(hallucinated_text, features)
    
    # Grounding check failed -> is_grounded = False
    assert is_grounded is False

def test_debate_swarm_rejects_hallucination():
    """Test tích hợp, Agent chủ động từ chối kết quả hallucinate"""
    agent = JudgeAgent()
    
    # Để test hàm chính sinh ra lỗi, ta monkeypatch explanation
    probas = {"m1_match2": 0.8, "m2_match2": 0.1}
    features = {"gan_a": 10.5, "freq_7": 2.0}
    
    # Chúng ta dùng "gan_a" trong explanation, nhưng đổi features để explanation chứa "10.5" mà features thực tế không có
    bad_features = {"gan_a": 9.0, "freq_7": 2.0}
    
    result = agent.debate_signals(probas, bad_features, divergence=0.5)
    
    assert result.is_hallucinated is True
    assert result.xai_explanation == "Hệ thống phát hiện AI Hallucination. Báo cáo giải thích bị từ chối."
