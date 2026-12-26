"""Chronological summer training, autumn validation, untouched winter holdout."""
from argparse import ArgumentParser
from datetime import date
from hashlib import sha256
import json
from pathlib import Path

import pandas as pd
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from .historical_demo import FORECAST_FEATURES, SEASON_FEATURES, scores


def evaluate_winter(panel, *, validation_start=date(2024, 9, 1), winter_start=date(2024, 12, 1), winter_end=date(2025, 2, 28)):
    if not validation_start < winter_start <= winter_end:
        raise ValueError('Expected validation before winter holdout')
    panel = panel.copy()
    panel['target_date'] = pd.to_datetime(panel.target_date).dt.date
    if panel.duplicated(['h3_cell', 'target_date']).any():
        raise ValueError('Duplicate cell/day')
    usable = panel.dropna(subset=['label_detection', *FORECAST_FEATURES, *SEASON_FEATURES])
    train = usable.loc[usable.target_date < validation_start]
    validation = usable.loc[usable.target_date.between(validation_start, winter_start, inclusive='left')]
    winter = usable.loc[usable.target_date.between(winter_start, winter_end)]
    report = {'mode': 'retrospective_winter_holdout', 'validation_start': str(validation_start),
              'winter_start': str(winter_start), 'winter_end': str(winter_end), 'models': {},
              'observations_model': {'status': 'blocked_missing_historical_as_issued_station_observations'},
              'coverage': {}}
    for name, part in [('train', train), ('validation', validation), ('winter_test', winter)]:
        report['coverage'][name] = {'rows': len(part), 'days': int(part.target_date.nunique()),
                                    'positive_cell_days': int(part.label_detection.sum()),
                                    'first_date': str(part.target_date.min()) if len(part) else None,
                                    'last_date': str(part.target_date.max()) if len(part) else None}
    if train.label_detection.nunique() != 2 or not len(winter):
        report['status'] = 'insufficient_training_classes_or_winter_rows'
        return report
    for name, features in [('seasonal', SEASON_FEATURES), ('forecast_only', FORECAST_FEATURES),
                           ('forecast_and_calendar', FORECAST_FEATURES + SEASON_FEATURES)]:
        model = make_pipeline(StandardScaler(), LogisticRegression(max_iter=1000))
        model.fit(train[features], train.label_detection.astype(int))
        report['models'][name] = {split: scores(part, model.predict_proba(part[features])[:, 1])
                                 for split, part in [('train', train), ('validation', validation), ('winter_test', winter)] if len(part)}
    report['limits'] = ['Archived IFS values do not verify historical midnight publication.',
                        'Recurrence exclusions were identified retrospectively.',
                        'Winter contains very few positives; no model selected for operational use.',
                        'No winter labels or covariates are used to fit or tune these models.']
    return report


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument('panel', type=Path)
    parser.add_argument('output', type=Path)
    args = parser.parse_args()
    report = evaluate_winter(pd.read_parquet(args.panel))
    report['input_sha256'] = sha256(args.panel.read_bytes()).hexdigest()
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2, allow_nan=False), encoding='utf-8')
    print(json.dumps(report, indent=2))

if __name__ == '__main__':
    main()
