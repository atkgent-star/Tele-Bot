import os
import ast
import pytest

FORBIDDEN_IMPORTS = {"xgboost", "optuna", "sklearn"}

def get_imports(filepath):
    with open(filepath, "r", encoding="utf-8") as f:
        tree = ast.parse(f.read(), filename=filepath)
        
    imports = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                imports.add(alias.name.split('.')[0])
        elif isinstance(node, ast.ImportFrom):
            if node.module:
                imports.add(node.module.split('.')[0])
                
    return imports

@pytest.mark.parametrize("script_name", ["report_ops.py", "report_cio.py"])
def test_no_ml_libraries_in_reports(script_name):
    script_path = os.path.join(os.path.dirname(__file__), "..", "src", "scripts", script_name)
    
    # Ensure script exists
    assert os.path.exists(script_path), f"Script not found: {script_path}"
    
    # Get imports
    actual_imports = get_imports(script_path)
    
    # Check for forbidden imports
    violations = FORBIDDEN_IMPORTS.intersection(actual_imports)
    
    assert not violations, f"CRITICAL: {script_name} MUST NOT import ML libraries! Found violations: {violations}"
