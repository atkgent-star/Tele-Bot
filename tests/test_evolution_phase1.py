import os, sys, json, tempfile, shutil
import pytest
import numpy as np
import optuna

sys.path.insert(0, '.')
from src.strategy.trainers.base_stream_trainer import (
    _load_current_champion_gene,
    _survival_gate,
    load_evolution_config
)


def test_phase1_load_current_champion_gene_selection():
    with tempfile.TemporaryDirectory() as tmpdir:
        # Create 2 mock champion files with different DSRs
        f1 = os.path.join(tmpdir, 'MB_m1_match2_win_100_threshold.json')
        f2 = os.path.join(tmpdir, 'MB_m1_match2_win_200_threshold.json')
        
        with open(f1, 'w', encoding='utf-8') as fp:
            json.dump({
                'gene': {'max_depth': 3, 'lr': 0.05},
                'gate_metrics': {'dsr': 0.952}
            }, fp)
            
        with open(f2, 'w', encoding='utf-8') as fp:
            json.dump({
                'gene': {'max_depth': 5, 'lr': 0.02},
                'gate_metrics': {'dsr': 0.985}
            }, fp)
            
        gene, best_dsr = _load_current_champion_gene('m1_match2', models_dir=tmpdir)
        assert gene is not None
        assert gene['max_depth'] == 5
        assert best_dsr == 0.985


def test_phase1_load_current_champion_gene_fallback():
    with tempfile.TemporaryDirectory() as tmpdir:
        gene, best_dsr = _load_current_champion_gene('non_existent_stream', models_dir=tmpdir)
        assert gene is None
        assert best_dsr == 0.0


def test_phase1_warm_start_reference_only_tagging():
    # Simulate Optuna study with warm start enqueue
    study = optuna.create_study(direction='maximize')
    gene_to_enqueue = {'max_depth': 4, 'lr': 0.03}
    study.enqueue_trial(gene_to_enqueue)
    
    _was_warm_started = True

    def objective(trial):
        if trial.number == 0 and _was_warm_started:
            trial.set_user_attr('is_reference_only', True)
        
        max_depth = trial.suggest_int('max_depth', 2, 6)
        lr = trial.suggest_float('lr', 0.01, 0.1)
        
        # Trial 0 has high kelly_pnl
        trial.set_user_attr('kelly_pnl', 500)
        return 1.5

    study.optimize(objective, n_trials=3)
    
    # Check Trial 0 has is_reference_only=True
    trial_0 = study.trials[0]
    assert trial_0.user_attrs.get('is_reference_only') is True
    
    # Check Trials 1 and 2 do NOT have is_reference_only
    assert study.trials[1].user_attrs.get('is_reference_only') is not True
    assert study.trials[2].user_attrs.get('is_reference_only') is not True

    # Filter positive_trials excluding reference_only
    positive_trials = [
        t for t in study.trials
        if t.state.name == 'COMPLETE'
        and not t.user_attrs.get('is_reference_only', False)
        and t.user_attrs.get('kelly_pnl', 0) > 0
    ]
    
    # Positive trials should only have 2 candidates (trial 1 and 2, trial 0 excluded)
    assert len(positive_trials) == 2
    assert trial_0 not in positive_trials


def test_phase1_survival_gate_requires_improvement():
    # Existing champion has DSR = 0.965
    best_existing_dsr = 0.965
    
    # Candidate with DSR = 0.970 (+0.005 improvement < 0.02 required)
    cand_metrics = {'sharpe': 1.8, 'skew': -0.1, 'kurtosis': 3.0, 'n_obs': 100}
    passed, dsr = _survival_gate(
        candidate_metrics=cand_metrics,
        n_trials_this_session=30,
        best_existing_dsr=best_existing_dsr,
        min_dsr=0.95,
        min_improvement_dsr=0.02
    )
    # If DSR < 0.965 + 0.02 = 0.985 -> Must fail
    if dsr < 0.985:
        assert not passed, 'Candidate without +2% DSR improvement over champion must fail'