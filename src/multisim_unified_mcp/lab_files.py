"""Safe file boundaries for offline Multisim project codec operations."""

from pathlib import Path
from os import link, replace
from shutil import copyfile
from tempfile import TemporaryDirectory

from .ascii_paths import staging_root


class StagedCodec:
    """Keep codec intermediate files off the source paths and out of Unicode paths."""

    def __init__(self, codec):
        self.codec = codec

    def decode(self, source, output_xml=None, *, overwrite=True):
        return self._convert(source, output_xml or source + ".xml", ".ms14", ".xml",
                             self.codec.decode, "xml", overwrite)

    def encode(self, source, output_ms14=None, *, overwrite=True):
        return self._convert(source, output_ms14 or source.removesuffix(".xml"), ".xml", ".ms14",
                             self.codec.encode, "ms14", overwrite)

    @staticmethod
    def _convert(source, output, input_suffix, output_suffix, convert, key, overwrite):
        target = Path(output).resolve()
        if target == Path(source).resolve():
            raise ValueError("The output must differ from the source")
        if not overwrite and target.exists():
            raise FileExistsError(target)
        with TemporaryDirectory(dir=staging_root(), prefix="codec-") as directory:
            staged = Path(directory)
            source_copy = staged / ("source" + input_suffix)
            output_copy = staged / ("output" + output_suffix)
            copyfile(source, source_copy)
            convert(str(source_copy), str(output_copy))
            target.parent.mkdir(parents=True, exist_ok=True)
            with TemporaryDirectory(dir=target.parent, prefix=".codec-") as publish:
                ready = Path(publish) / "ready"
                copyfile(output_copy, ready)
                if overwrite:
                    replace(ready, target)
                else:
                    link(ready, target)
        return {key: str(target), "size": target.stat().st_size}


def _path(value, suffix, label):
    path = Path(value).expanduser()
    if not path.is_absolute() or path.suffix.casefold() != suffix:
        raise ValueError(f"{label} must be an absolute {suffix} path")
    return path.resolve()


def decode_ms14(codec, source_path, output_xml=None, overwrite=False):
    source = _path(source_path, ".ms14", "source_path")
    if not source.is_file():
        raise FileNotFoundError(source)
    target = _path(output_xml, ".xml", "output_xml") if output_xml else source.with_suffix(".ms14.xml")
    if target == source:
        raise ValueError("The XML output must not replace the source project")
    if target.exists() and not overwrite:
        raise FileExistsError(target)
    result = codec.decode(str(source), str(target), overwrite=overwrite)
    return {"source_path": str(source), **result}


def encode_ms14(codec, source_xml, output_path, overwrite=False):
    source = _path(source_xml, ".xml", "source_xml")
    target = _path(output_path, ".ms14", "output_path")
    if not source.is_file():
        raise FileNotFoundError(source)
    if source == target:
        raise ValueError("The encoded project must not replace the XML source")
    if target.exists() and not overwrite:
        raise FileExistsError(target)
    result = codec.encode(str(source), str(target), overwrite=overwrite)
    return {"source_xml": str(source), **result}
