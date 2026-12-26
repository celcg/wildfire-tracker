"""Extract partial D-1 station observations from timestamped, hashed captures."""

from argparse import ArgumentParser
from datetime import date, datetime, timedelta, timezone
from hashlib import sha256
from email.utils import parsedate_to_datetime
import json
from math import isfinite
from pathlib import Path

from .weather_capture import PILOT_PARAMETERS, issuance_utc


def extract(payload, *, target_day, acquired_at):
    if acquired_at.utcoffset() is None:
        raise ValueError('Acquisition time must include timezone')
    end = issuance_utc(target_day)
    if acquired_at > end:
        raise ValueError('Capture arrived after issuance cutoff')
    start = issuance_utc(target_day - timedelta(days=1))
    expected = int((end - start).total_seconds() // 3600)
    result = []
    for station in payload['listHorarios']:
        measures = {name: {} for name in PILOT_PARAMETERS}
        for row in station['listaInstantes']:
            stamp = datetime.fromisoformat(row['instanteLecturaUTC'])
            if stamp.tzinfo is None:
                stamp = stamp.replace(tzinfo=timezone.utc)
            if not start <= stamp < end or stamp > acquired_at:
                continue
            for measure in row.get('listaMedidas', []):
                for name, code in PILOT_PARAMETERS.items():
                    if measure.get('codigoParametro') != code:
                        continue
                    value = measure.get('valor')
                    valid = (measure.get('lnCodigoValidacion') == 1
                             and type(value) in (float, int) and isfinite(value)
                             and value != -9999)
                    candidate = float(value) if valid else None
                    previous = measures[name].setdefault(stamp, candidate)
                    if previous != candidate:
                        measures[name][stamp] = None
        features = {}
        for name, entries in measures.items():
            values = [value for value in entries.values() if value is not None]
            aggregate = None
            if values:
                aggregate = (sum(values) / len(values) if name == 'relative_humidity_mean'
                             else sum(values) if name == 'precipitation' else max(values))
            features[name] = {'observed_value': aggregate, 'valid_original_hours': len(values),
                              'expected_hours': expected, 'complete_day': len(values) == expected}
        result.append({'station_id': str(station['idEstacion']),
                       'station_name': station.get('estacion'), 'features': features})
    return {'target_date': target_day.isoformat(), 'observation_date': (target_day - timedelta(days=1)).isoformat(),
            'acquired_at_utc': acquired_at.isoformat(), 'issued_at_utc': end.isoformat(),
            'scope': 'station_partial_previous_day_original_valid_only', 'stations': result}


def build_report(root):
    captures, rejected = [], []
    for path in sorted(Path(root).rglob('manifest.json')):
        try:
            manifest = json.loads(path.read_text(encoding='utf-8'))
            source = manifest['sources']['observations']
            if source.get('error'):
                raise ValueError(source['error'])
            filename = source['file']
            if Path(filename).name != filename:
                raise ValueError('Observation filename must be local to capture')
            raw = (path.parent / filename).read_bytes()
            if sha256(raw).hexdigest() != source['sha256']:
                raise ValueError('Observation checksum mismatch')
            target_day = date.fromisoformat(manifest['target_day'])
            if source.get('server_date'):
                server_time = parsedate_to_datetime(source['server_date'])
                if server_time.utcoffset() is None or server_time > issuance_utc(target_day):
                    raise ValueError('Server response time is after issuance cutoff or lacks timezone')
            record = extract(json.loads(raw), target_day=target_day,
                             acquired_at=datetime.fromisoformat(source['acquired_at_utc']))
            record.update(manifest=str(path), source_url=source['url'], sha256=source['sha256'])
            captures.append(record)
        except (ValueError, KeyError, TypeError, OSError) as error:
            rejected.append({'manifest': str(path), 'reason': str(error)})
    return {'captures': captures, 'rejected': rejected,
            'limitations': ['Station summaries do not establish Galicia-wide cell weather coverage.',
                           'Partial-day sums and extrema describe observed hours only.',
                           'No historical arrival evidence is inferred from reading timestamps.',
                           'No observation-trained probability is published without winter validation.']}


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument('captures', type=Path)
    parser.add_argument('output', type=Path)
    args = parser.parse_args()
    report = build_report(args.captures)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    temporary = args.output.with_suffix('.json.tmp')
    temporary.write_text(json.dumps(report, indent=2, allow_nan=False), encoding='utf-8')
    temporary.replace(args.output)
    print(json.dumps({'accepted_captures': len(report['captures']), 'rejected_captures': len(report['rejected'])}))


if __name__ == '__main__':
    main()
