import csv
import io
import json
from pathlib import PurePath


def records(file, filename):
    ext = PurePath(filename or "").suffix.lower()
    stream = io.TextIOWrapper(file, encoding="utf-8-sig", newline="")
    try:
        if ext == ".json":
            payload = json.load(stream)
            for index, row in enumerate(payload if isinstance(payload, list) else [payload], 1):
                yield index, row, None
        elif ext == ".csv":
            reader = csv.DictReader(stream, strict=True)
            headers = reader.fieldnames or []
            if len(set(headers)) != len(headers) or not {"message", "msg", "event"}.intersection(
                headers
            ):
                raise ValueError("CSV requires unique headers and a message, msg or event column")
            for index, row in enumerate(reader, 2):
                yield (
                    index,
                    row,
                    "Wrong number of CSV columns" if None in row or None in row.values() else None,
                )
        elif ext in {".jsonl", ".txt", ".log"}:
            for index, line in enumerate(stream, 1):
                line = line.rstrip("\r\n")
                if not line.strip():
                    continue
                try:
                    yield index, json.loads(line) if ext == ".jsonl" else line, None
                except (ValueError, RecursionError):
                    yield index, None, "Invalid JSON"
        else:
            raise ValueError("Use a .json, .jsonl, .csv, .log or .txt file")
    except (csv.Error, UnicodeError, RecursionError) as exc:
        raise ValueError("Invalid file encoding or structure") from exc
    finally:
        stream.detach()
