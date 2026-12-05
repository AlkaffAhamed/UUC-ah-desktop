"""Portable configuration storage with exact JSON numbers and explicit recovery sources."""

from contextlib import contextmanager
from copy import deepcopy
from dataclasses import dataclass
from datetime import datetime, timezone
from decimal import Decimal
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import tempfile
from uuid import uuid4

from integrity import Diagnostic, has_errors, validate


BACKUP_LIMIT = 10
_WHITESPACE = re.compile(r"[ \t\n\r]*")


class StorageError(ValueError):
    """Configuration could not be read, validated or committed."""


class ExternalChangeError(StorageError):
    """The file has been changed since this session read or saved it."""


def _ordered_object(pairs):
    item = {}
    for key, value in pairs:
        if key in item:
            raise StorageError(f"Duplicate JSON key {key!r}.")
        item[key] = value
    return item


def _valid_unicode(value):
    """Reject escaped lone surrogates that cannot round-trip through UTF-8."""
    if isinstance(value, str):
        value.encode("utf-8")
    elif isinstance(value, list):
        for item in value:
            _valid_unicode(item)
    elif isinstance(value, dict):
        for key, item in value.items():
            _valid_unicode(key)
            _valid_unicode(item)
    return value


def _nonfinite(token):
    raise StorageError(f"Nonfinite JSON number {token!r}.")


_DECODER = json.JSONDecoder(
    object_pairs_hook=_ordered_object, parse_float=Decimal, parse_constant=_nonfinite,
)


def loads(raw):
    """Read ordered JSON and preserve decimal literals without a float round trip."""
    text = raw.decode("utf-8-sig") if isinstance(raw, bytes) else raw
    return _valid_unicode(_DECODER.decode(text))


def _restore_legacy_accents(config):
    """Use the current replacement colour when opening pre-Pink data."""
    updated = False
    if isinstance(config, dict):
        for category in config.values():
            if isinstance(category, dict) and category.get("color") == "lime":
                category["color"] = "pink"
                updated = True
    return updated


def dumps(config):
    """Write exact Decimal values as JSON numeric tokens."""
    def encode(value, depth):
        if isinstance(value, Decimal):
            if not value.is_finite():
                raise StorageError("Cannot write a nonfinite conversion factor.")
            return str(value)
        if isinstance(value, dict):
            return collection(
                ((json.dumps(key, ensure_ascii=False) + ": " + encode(item, depth + 1))
                 for key, item in value.items()), depth, "{", "}",
            )
        if isinstance(value, list):
            if not any(isinstance(item, (dict, list)) for item in value):
                return "[" + ", ".join(encode(item, depth + 1) for item in value) + "]"
            return collection((encode(item, depth + 1) for item in value), depth, "[", "]")
        return json.dumps(value, ensure_ascii=False, allow_nan=False)

    def collection(items, depth, start, end):
        indent = "  " * (depth + 1)
        content = (",\n" + indent).join(items)
        return start + ("\n" + indent + content + "\n" + "  " * depth if content else "") + end

    return (encode(config, 0) + "\n").encode("utf-8")


def salvage_prefix(raw):
    """Read only complete, strictly parsed categories preceding syntax damage."""
    if not raw:
        return {}
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        return {}
    index = _WHITESPACE.match(text).end()
    if index == len(text) or text[index] != "{":
        return {}
    index += 1
    complete = {}
    duplicate = set()
    while index < len(text):
        try:
            key, end = _DECODER.raw_decode(text, _WHITESPACE.match(text, index).end())
            colon = _WHITESPACE.match(text, end).end()
            if not isinstance(key, str) or text[colon:colon + 1] != ":":
                break
            category, end = _DECODER.raw_decode(text, _WHITESPACE.match(text, colon + 1).end())
            _valid_unicode(key)
            _valid_unicode(category)
        except (ValueError, RecursionError):
            break
        delimiter = _WHITESPACE.match(text, end).end()
        if text[delimiter:delimiter + 1] not in (",", "}", ""):
            break
        if key in complete:
            duplicate.add(key)
        complete[key] = category
        if text[delimiter:delimiter + 1] != ",":
            break
        index = delimiter + 1
    return {key: category for key, category in complete.items() if key not in duplicate}


def _timestamp():
    return f"{datetime.now(timezone.utc):%Y%m%dT%H%M%S.%fZ}-{uuid4().hex[:8]}"


def _read_optional(path):
    try:
        return path.read_bytes()
    except FileNotFoundError:
        return None


def _atomic_write(path, data, check=None, *, overwrite=True):
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="wb", dir=path.parent, prefix=f".{path.name}.", suffix=".tmp", delete=False,
        ) as stream:
            temporary = Path(stream.name)
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
        if check:
            check(temporary)
        if overwrite:
            os.replace(temporary, path)
        elif os.name == "nt":
            os.rename(temporary, path)
        else:
            os.link(temporary, path)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


@contextmanager
def _writer_lock(backup_dir):
    """Prevent concurrent saves from cooperating application instances."""
    backup_dir.mkdir(parents=True, exist_ok=True)
    with (backup_dir / ".write.lock").open("a+b") as stream:
        if os.name == "nt":
            import msvcrt
            stream.seek(0)
            msvcrt.locking(stream.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl
            fcntl.flock(stream, fcntl.LOCK_EX | fcntl.LOCK_NB)
        # Closing the handle releases the operating-system lock on both platforms.
        yield


@dataclass
class LoadResult:
    active: dict | None
    working: dict
    diagnostics: list[Diagnostic]
    damaged: bool
    notices: list[str]
    partial: bool = False


@dataclass
class SaveResult:
    active: dict
    diagnostics: list[Diagnostic]
    notices: list[str]


class ConfigStore:
    def __init__(self, app_root, *, backup_dir=None):
        self.path = Path(app_root) / "config" / "config.json"
        adjacent_backups = self.path.parent / "backups"
        self.backup_dir = adjacent_backups if backup_dir is None else Path(backup_dir)
        self._backup_locations = tuple(dict.fromkeys((self.backup_dir, adjacent_backups)))
        self.lastgood = self.backup_dir / "config.lastgood.json"
        self._baseline = None
        self._loaded = False

    @classmethod
    def for_executable(cls, executable, data_root):
        """Select the portable or per-user configuration for a packaged launch."""
        portable = Path(executable).resolve().parent
        data_root = Path(data_root)
        backups = data_root / "backups"
        if (portable / "config").is_dir():
            identity = os.path.normcase(str((portable / "config").resolve()))
            key = sha256(os.fsencode(identity)).hexdigest()
            return cls(portable, backup_dir=backups / "portable" / key)
        return cls(data_root, backup_dir=backups / "standalone")

    def seed_library(self, source):
        """Install the bundled config once and preserve existing data and recovery."""
        if self.path.exists():
            return
        with _writer_lock(self.backup_dir):
            if self.path.exists() or self.recover_sources():
                return
            try:
                _atomic_write(self.path, Path(source).read_bytes(), overwrite=False)
            except FileExistsError:
                # A file created during seeding belongs to its creator.
                return

    def recover_sources(self):
        """Return independently validated current and legacy snapshots."""
        sources = []
        seen = set()
        files = []
        for directory in self._backup_locations:
            files.append(directory / self.lastgood.name)
            files.extend(sorted(directory.glob("config.previous-*.json"), reverse=True))
        for path in files:
            try:
                raw = path.read_bytes()
                if raw in seen:
                    continue
                config = loads(raw)
                _restore_legacy_accents(config)
                if not has_errors(validate(config)):
                    sources.append((path.name, config))
                    seen.add(raw)
            except (OSError, ValueError, RecursionError):
                continue
        return sources

    def load(self):
        self._loaded = False
        diagnostics = []
        notices = []
        partial = False
        try:
            raw = _read_optional(self.path)
        except OSError as error:
            raw = None
            diagnostics.append(Diagnostic("error", f"Could not read config/config.json: {error}"))
        else:
            self._loaded = True
        self._baseline = raw
        if raw is None:
            working = {}
            partial = True
            if not diagnostics:
                diagnostics.append(Diagnostic("error", "Missing config/config.json. Copy in a library or recover a backup."))
        else:
            try:
                working = loads(raw)
            except (ValueError, RecursionError) as error:
                working = salvage_prefix(raw)
                partial = True
                diagnostics.append(Diagnostic(
                    "error", f"Invalid configuration JSON: {error}. "
                    f"Found {len(working)} complete categories before the damage.",
                ))
            if _restore_legacy_accents(working):
                notices.append("Opened the retired Lime accent as Pink. Save to keep the new colour.")
            diagnostics.extend(validate(working))
            if not isinstance(working, dict):
                working = {}
                partial = True
        if has_errors(diagnostics):
            sources = self.recover_sources()
            fallback = sources[0][1] if sources else None
            return LoadResult(fallback, working, diagnostics, True, notices, partial)
        try:
            with _writer_lock(self.backup_dir):
                # A manually swapped library may differ from the most recent
                # validated snapshot. Archive that snapshot before promoting it.
                previous_good = _read_optional(self.lastgood)
                if self._is_verified(previous_good) and previous_good != raw:
                    self._archive(previous_good, validated=True)
                if _read_optional(self.path) != raw:
                    raise ExternalChangeError("config/config.json was changed while opening it.")
                if previous_good != raw:
                    _atomic_write(self.lastgood, raw)
                self._prune(notices)
        except (OSError, StorageError) as error:
            notices.append(f"Loaded the active configuration. Could not update backups: {error}")
        return LoadResult(working, deepcopy(working), diagnostics, False, notices)

    @staticmethod
    def _is_verified(raw):
        if raw is None:
            return False
        try:
            config = loads(raw)
            _restore_legacy_accents(config)
            return not has_errors(validate(config))
        except (ValueError, RecursionError):
            return False

    def _archive(self, raw, *, validated):
        kind = "previous" if validated else "damaged"
        _atomic_write(self.backup_dir / f"config.{kind}-{_timestamp()}.json", raw)

    def _prune(self, notices):
        backups = sorted(self.backup_dir.glob("config.previous-*.json"), reverse=True)
        for old in backups[BACKUP_LIMIT:]:
            try:
                old.unlink()
            except OSError as error:
                notices.append(f"Could not remove expired backup {old.name}: {error}")

    def save(self, config, *, acknowledge_warnings=False, overwrite=False):
        diagnostics = validate(config)
        if has_errors(diagnostics):
            raise StorageError("Correct the validation errors before saving.")
        if diagnostics and not acknowledge_warnings:
            raise StorageError("Acknowledge the validation warnings before saving.")
        try:
            data = dumps(config)
            persisted = loads(data)
        except (TypeError, ValueError, RecursionError) as error:
            raise StorageError(f"Could not serialize the configuration: {error}") from error
        if has_errors(validate(persisted)) or persisted != config:
            raise StorageError("Configuration failed serialization verification.")
        notices = []
        try:
            with _writer_lock(self.backup_dir):
                previous = _read_optional(self.path)
                if not overwrite and (not self._loaded or previous != self._baseline):
                    raise ExternalChangeError(
                        "config/config.json changed outside this session. Reload or explicitly overwrite."
                    )
                if previous is not None and previous != data:
                    self._archive(previous, validated=self._is_verified(previous))

                def verify_temporary_file(path):
                    if path.read_bytes() != data:
                        raise StorageError("The temporary configuration did not match the verified data.")
                    if _read_optional(self.path) != previous:
                        raise ExternalChangeError("config/config.json changed during Save. Try again.")

                _atomic_write(self.path, data, verify_temporary_file)
                self._baseline = data
                self._loaded = True
                try:
                    _atomic_write(self.lastgood, data)
                    self._prune(notices)
                except OSError as error:
                    notices.append(f"Saved the active configuration. Could not update backups: {error}")
        except OSError as error:
            raise StorageError(f"Could not save config/config.json: {error}") from error
        return SaveResult(persisted, diagnostics, notices)
