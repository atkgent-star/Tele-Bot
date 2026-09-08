import json
import os
import shutil
import glob
from datetime import datetime

class ModelArchiver:
    def __init__(self, archive_dir="models_archive"):
        self.archive_dir = archive_dir
        if not os.path.exists(self.archive_dir):
            os.makedirs(self.archive_dir)

    def archive_model(self, report_card_path, reason="Eliminated"):
        """Archive a model by keeping its metadata/rules and deleting the heavy binary."""
        if not os.path.exists(report_card_path):
            return False

        try:
            with open(report_card_path, 'r', encoding='utf-8') as f:
                report_card = json.load(f)
                
            model_id = report_card.get('model_id', 'unknown_model')
            model_path = report_card.get('model_path', '')
            rules_path = report_card.get('rules_path', '')
            
            # Extract DNA Fingerprint (Hyperparameters) if model file exists
            dna_fingerprint = {}
            if model_path and os.path.exists(model_path):
                try:
                    with open(model_path, 'r', encoding='utf-8') as f:
                        model_data = json.load(f)
                        # Depending on XGBoost JSON format, hyperparams might be nested.
                        # Usually under learner -> learner_model_param or something similar
                        # For now we'll try to extract what we can, or just save an empty dict
                        if 'learner' in model_data and 'learner_model_param' in model_data['learner']:
                            dna_fingerprint = model_data['learner']['learner_model_param']
                except Exception:
                    pass
            
            # Construct archive record
            archive_record = {
                "model_id": model_id,
                "archived_at": datetime.now().isoformat(),
                "archive_reason": reason,
                "last_rank": report_card.get('rank', 'Unknown'),
                "report_card": report_card,
                "allocation_rules": report_card.get('capital_rules', {}),
                "dna_fingerprint": dna_fingerprint
            }
            
            # Save archive file
            archive_path = os.path.join(self.archive_dir, f"{model_id}_archive.json")
            with open(archive_path, 'w', encoding='utf-8') as f:
                json.dump(archive_record, f, indent=4)
                
            # Delete original files
            if model_path and os.path.exists(model_path):
                os.remove(model_path)
            if rules_path and os.path.exists(rules_path):
                os.remove(rules_path)
            
            # Delete holdout report and report card
            orig_report = report_card.get('original_report_path', '')
            if orig_report and os.path.exists(orig_report):
                os.remove(orig_report)
            os.remove(report_card_path)
            
            return True
        except Exception as e:
            print(f"Error archiving model {report_card_path}: {e}")
            return False

    def batch_archive(self, model_cards, reason="Cleanup Eliminated"):
        count = 0
        for card in model_cards:
            # card is a dict or a file path
            path = card
            if isinstance(card, dict):
                path = card.get('report_card_path') # Assuming we add this if needed
                
            if isinstance(path, str) and os.path.exists(path):
                if self.archive_model(path, reason):
                    count += 1
        return count

if __name__ == "__main__":
    archiver = ModelArchiver()
    print("Archiver ready.")
