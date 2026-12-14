from __future__ import annotations

import argparse
import os
import sys
import time
import traceback
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Sequence

from . import __version__
from .analysis import ALGORITHM_NAMES, find_shortest_path, run_analysis
from .data import load_dataset
from .errors import InputDataError, OsintGraphError
from .graph import build_graph
from .models import Filters
from .profiles import normalize_node_id, read_aliases, write_aliases
from .reporting import export_interactions, make_report, write_analysis_outputs, write_path_output

EXAMPLES = """نمونه‌ها:
  python -m osint_graph.cli validate --input sample.json
  python -m osint_graph.cli analyze --input sample.json --output-dir results --algorithm all
  python -m osint_graph.cli analyze --input sample.json --platform reddit --algorithm pagerank
  python -m osint_graph.cli analyze --input sample.csv --relation mentions --start-time 2025-01-01T00:00:00Z --algorithm betweenness --betweenness-k 100
  python -m osint_graph.cli path --input sample.json --source reddit:user1 --target telegram:channel1
  python -m osint_graph.cli export --input sample.json --format csv --output results/report.csv
  python -m osint_graph.cli profile set --file results/aliases.json --node reddit:user1 --alias "گره نمونه"
  python -m osint_graph.cli analyze --input sample.json --profile results/aliases.json --algorithm pagerank

فیلترهای platform و relation را می‌توان چند بار تکرار کرد؛ مقادیر هر فیلتر با OR و دسته‌های مختلف با AND ترکیب می‌شوند.
"""


class CliArgumentError(Exception):
    pass


class PersianArgumentParser(argparse.ArgumentParser):
    def __init__(self, *args: Any, **kwargs: Any) -> None:
        kwargs["add_help"] = False
        super().__init__(*args, **kwargs)
        self.add_argument("-h", "--help", action="help", help="نمایش این راهنما و خروج")

    def error(self, message: str) -> None:
        raise CliArgumentError(message)


def _add_ui_options(parser: argparse.ArgumentParser, subcommand: bool = False) -> None:
    default = argparse.SUPPRESS if subcommand else False
    parser.add_argument("--debug", action="store_true", default=default, help="نمایش جزئیات فنی خطا")
    parser.add_argument("--quiet", action="store_true", default=default, help="فقط پیام کوتاه نتیجه را نمایش بده")
    parser.add_argument("--no-color", action="store_true", default=default, help="غیرفعال‌کردن رنگ ترمینال")


def _add_filters(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--platform", action="append", default=[], metavar="NAME", help="فیلتر platform؛ قابل‌تکرار")
    parser.add_argument("--relation", action="append", default=[], metavar="TYPE", help="فیلتر relation؛ قابل‌تکرار")
    parser.add_argument("--start-time", metavar="ISO8601", help="ابتدای بازهٔ زمانی، شامل این لحظه")
    parser.add_argument("--end-time", metavar="ISO8601", help="انتهای بازهٔ زمانی، شامل این لحظه")


def build_parser() -> argparse.ArgumentParser:
    parser = PersianArgumentParser(
        prog="python -m osint_graph.cli",
        description=f"گشتاپو {__version__} — تحلیل آفلاین گراف تعاملات عمومی یا مجاز.\nدستورهای اصلی: analyze، validate، path، export، profile.",
        epilog=EXAMPLES,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    _add_ui_options(parser)
    subparsers = parser.add_subparsers(dest="command", metavar="COMMAND")

    validate = subparsers.add_parser("validate", help="اعتبارسنجی فایل CSV یا JSON", description="طرح داده و رکوردهای ورودی را بررسی می‌کند.")
    validate.add_argument("--input", required=True, help="مسیر فایل .csv یا .json")
    _add_ui_options(validate, True)
    validate.set_defaults(handler=_handle_validate)

    analyze = subparsers.add_parser("analyze", help="اجرای الگوریتم‌های گراف و ذخیرهٔ گزارش", description="رتبه‌بندی، واسطه‌ها و اجتماع‌ها را محاسبه می‌کند.")
    analyze.add_argument("--input", required=True, help="مسیر فایل .csv یا .json")
    analyze.add_argument("--output-dir", default="results", help="پوشهٔ گزارش؛ پیش‌فرض: results")
    analyze.add_argument("--algorithm", action="append", choices=("all", *ALGORITHM_NAMES), help="الگوریتم؛ قابل‌تکرار، پیش‌فرض: all")
    analyze.add_argument("--betweenness-k", type=int, metavar="N", help="نمونه‌گیری تقریبی betweenness با N گره؛ حذف گزینه یعنی محاسبهٔ دقیق")
    analyze.add_argument("--top", type=int, default=10, help="تعداد ردیف‌های نمایشی هر جدول؛ پیش‌فرض: 10")
    analyze.add_argument("--draw", action="store_true", help="ذخیرهٔ graph.png با برچسب‌های مستعار؛ نیازمند requirements-optional.txt")
    analyze.add_argument("--profile", help="فایل محلی JSON برای نمایش نام مستعار گره‌ها؛ محاسبات و شناسه‌ها را تغییر نمی‌دهد")
    _add_filters(analyze)
    _add_ui_options(analyze, True)
    analyze.set_defaults(handler=_handle_analyze)

    path = subparsers.add_parser("path", help="یافتن کوتاه‌ترین مسیر جهت‌دار با Dijkstra", description="هزینهٔ مسیر از شدت تجمیع‌شدهٔ تعامل‌ها محاسبه می‌شود.")
    path.add_argument("--input", required=True, help="مسیر فایل .csv یا .json")
    path.add_argument("--source", required=True, help="شناسهٔ مبدأ به شکل platform:public_id")
    path.add_argument("--target", required=True, help="شناسهٔ مقصد به شکل platform:public_id")
    path.add_argument("--output", help="اختیاری: ذخیرهٔ مسیر در فایل .json یا .csv")
    path.add_argument("--profile", help="فایل محلی JSON نام‌های مستعار")
    _add_filters(path)
    _add_ui_options(path, True)
    path.set_defaults(handler=_handle_path)

    export = subparsers.add_parser("export", help="خروجی‌گرفتن از تعامل‌های نرمال‌شده", description="تعامل‌های معتبر را با حفظ منبع و فراداده صادر می‌کند.")
    export.add_argument("--input", required=True, help="مسیر فایل .csv یا .json")
    export.add_argument("--format", required=True, choices=("csv", "json"), help="قالب خروجی")
    export.add_argument("--output", required=True, help="مسیر فایل خروجی")
    _add_filters(export)
    _add_ui_options(export, True)
    export.set_defaults(handler=_handle_export)

    profile = subparsers.add_parser("profile", help="مدیریت نام‌های مستعار محلی گره‌ها", description="نام مستعار دستی برای شناسهٔ کامل هر گره؛ بدون تطبیق هویت یا ادغام حساب‌ها.")
    profile_actions = profile.add_subparsers(dest="profile_action", required=True, metavar="ACTION")
    profile_list = profile_actions.add_parser("list", help="نمایش نام‌های مستعار پروفایل")
    profile_list.add_argument("--file", required=True, help="مسیر فایل پروفایل JSON")
    _add_ui_options(profile_list, True)
    profile_list.set_defaults(handler=_handle_profile_list)
    profile_set = profile_actions.add_parser("set", help="افزودن یا ویرایش نام مستعار")
    profile_set.add_argument("--file", required=True, help="مسیر فایل پروفایل JSON")
    profile_set.add_argument("--node", required=True, help="شناسهٔ کامل platform:public_id")
    profile_set.add_argument("--alias", required=True, help="نام مستعار محلی، حداکثر ۱۶۰ نویسه")
    _add_ui_options(profile_set, True)
    profile_set.set_defaults(handler=_handle_profile_set)
    profile_remove = profile_actions.add_parser("remove", help="حذف نام مستعار از پروفایل")
    profile_remove.add_argument("--file", required=True, help="مسیر فایل پروفایل JSON")
    profile_remove.add_argument("--node", required=True, help="شناسهٔ کامل platform:public_id")
    _add_ui_options(profile_remove, True)
    profile_remove.set_defaults(handler=_handle_profile_remove)
    return parser


def _parse_time(value: str | None, option: str) -> datetime | None:
    if value is None:
        return None
    text = value.strip()
    if text.endswith("Z"):
        text = text[:-1] + "+00:00"
    try:
        parsed = datetime.fromisoformat(text)
    except ValueError as exc:
        raise InputDataError(f"{option} باید زمان ISO-8601 باشد؛ نمونه: 2025-01-31T12:30:00Z.") from exc
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc)


def _filters(args: argparse.Namespace) -> Filters:
    start_time = _parse_time(args.start_time, "--start-time")
    end_time = _parse_time(args.end_time, "--end-time")
    if start_time and end_time and start_time > end_time:
        raise InputDataError("--start-time نباید پس از --end-time باشد.")
    return Filters(tuple(args.platform), tuple(args.relation), start_time, end_time)


def _ansi(text: str, color: str, enabled: bool) -> str:
    return f"\033[{color}m{text}\033[0m" if enabled else text


def _color_enabled(args: argparse.Namespace) -> bool:
    return not args.no_color and "NO_COLOR" not in os.environ and sys.stdout.isatty()


def _status(args: argparse.Namespace, message: str) -> None:
    if not args.quiet:
        print(f"  {message}", file=sys.stderr)


def _table(title: str, headers: Sequence[str], rows: Sequence[Sequence[Any]], color: bool) -> None:
    if not rows:
        print(f"\n{title}: داده‌ای برای نمایش نیست.")
        return
    string_rows = [[str(cell) for cell in row] for row in rows]
    widths = [max(len(str(header)), *(len(row[index]) for row in string_rows)) for index, header in enumerate(headers)]
    top = "┌" + "┬".join("─" * (width + 2) for width in widths) + "┐"
    middle = "├" + "┼".join("─" * (width + 2) for width in widths) + "┤"
    bottom = "└" + "┴".join("─" * (width + 2) for width in widths) + "┘"
    print(f"\n{_ansi(title, '1;36', color)}")
    print(top)
    print("│" + "│".join(f" {str(value):<{width}} " for value, width in zip(headers, widths)) + "│")
    print(middle)
    for row in string_rows:
        print("│" + "│".join(f" {value:<{width}} " for value, width in zip(row, widths)) + "│")
    print(bottom)


def _load(args: argparse.Namespace) -> Any:
    _status(args, "در حال خواندن و اعتبارسنجی ورودی…")
    return load_dataset(args.input)


def _prevent_input_overwrite(input_value: str, outputs: Sequence[str | Path]) -> None:
    input_path = Path(input_value).resolve(strict=False)
    for output in outputs:
        if Path(output).resolve(strict=False) == input_path:
            raise InputDataError("مسیر خروجی با فایل ورودی یکسان است؛ مسیر خروجی دیگری انتخاب کنید.")


def _print_warnings(warnings: Sequence[str], color: bool, quiet: bool) -> None:
    if quiet:
        return
    for warning in warnings:
        print(_ansi(f"هشدار: {warning}", "33", color), file=sys.stderr)


def _handle_validate(args: argparse.Namespace) -> int:
    dataset = _load(args)
    if args.quiet:
        print(f"معتبر: {len(dataset.interactions)} تعامل")
    else:
        print(_ansi(f"✓ ورودی معتبر است: {len(dataset.interactions)} تعامل", "32", _color_enabled(args)))
        _print_warnings(dataset.warnings, _color_enabled(args), False)
        print("شناسه‌ها به شکل platform:public_id نگه داشته می‌شوند؛ این بررسی مجوز دسترسی به داده را تعیین نمی‌کند.")
    return 0


def _handle_analyze(args: argparse.Namespace) -> int:
    if args.top < 1:
        raise InputDataError("--top باید حداقل ۱ باشد.")
    output_dir = Path(args.output_dir)
    expected_outputs: list[Path] = [output_dir / "report.json", output_dir / "metrics.csv"]
    if args.draw:
        expected_outputs.append(output_dir / "graph.png")
    _prevent_input_overwrite(args.input, expected_outputs)
    started = time.perf_counter()
    dataset = _load(args)
    filters = _filters(args)
    _status(args, "در حال ساخت گراف و اجرای الگوریتم‌ها…")
    graph_data = build_graph(dataset.interactions, filters)
    aliases = read_aliases(args.profile) if args.profile else {}
    requested = args.algorithm or ["all"]
    results, settings = run_analysis(graph_data, requested, args.betweenness_k)
    for entries in results.values():
        for entry in entries:
            if entry["node"] in aliases:
                entry["alias"] = aliases[entry["node"]]
    elapsed = time.perf_counter() - started
    report = make_report(dataset, filters, graph_data, results, settings, elapsed)
    report.input["local_alias_profile"] = Path(args.profile).name if args.profile else None
    report.input["alias_note"] = "نام‌های مستعار برچسب‌های دستی و محلی‌اند؛ در محاسبه یا تطبیق هویت نقشی ندارند."
    graph_path: Path | None = None
    if args.draw:
        from .rendering import draw_graph

        graph_path = draw_graph(graph_data, results, Path(args.output_dir) / "graph.png")
    report_path, csv_path = write_analysis_outputs(report, args.output_dir)
    if args.quiet:
        print(f"گزارش ذخیره شد: {report_path} و {csv_path}")
        return 0

    color = _color_enabled(args)
    _table("خلاصهٔ تحلیل", ["مورد", "مقدار"], [
        ("تعامل پس از فیلتر", graph_data.filtered_count),
        ("گره", graph_data.directed.number_of_nodes()),
        ("یال جهت‌دار", graph_data.directed.number_of_edges()),
        ("زمان اجرا (ثانیه)", f"{elapsed:.4f}"),
    ], color)
    for algorithm, entries in results.items():
        if algorithm == "louvain":
            rows = [(entry["node"], entry.get("alias", ""), entry["community"]) for entry in entries[:args.top]]
            _table("اجتماع‌های Louvain (نمایش محدود)", ["گره", "نام مستعار", "اجتماع"], rows, color)
        else:
            rows = [(entry["node"], entry.get("alias", ""), f"{entry['score']:.8f}") for entry in entries[:args.top]]
            title = "رتبه‌بندی PageRank" if algorithm == "pagerank" else "Betweenness centrality"
            _table(title, ["گره", "نام مستعار", "امتیاز"], rows, color)
    _print_warnings(report.analysis["data_quality_warnings"], color, False)
    print("تذکر: امتیازها هویت، سوءنیت یا واقعی‌بودن رابطه را اثبات نمی‌کنند.")
    print(f"خروجی‌ها: {report_path} ، {csv_path}" + (f" ، {graph_path}" if graph_path else ""))
    return 0


def _handle_path(args: argparse.Namespace) -> int:
    if args.output:
        _prevent_input_overwrite(args.input, [args.output])
    dataset = _load(args)
    filters = _filters(args)
    graph_data = build_graph(dataset.interactions, filters)
    source = normalize_node_id(args.source, "--source")
    target = normalize_node_id(args.target, "--target")
    aliases = read_aliases(args.profile) if args.profile else {}
    result = find_shortest_path(graph_data, source, target)
    result["aliases"] = {node: aliases[node] for node in result["nodes"] if node in aliases}
    for hop in result["hops"]:
        hop["source_alias"] = aliases.get(hop["source"], "")
        hop["target_alias"] = aliases.get(hop["target"], "")
    result["alias_note"] = "نام‌های مستعار برچسب‌های دستی و محلی‌اند؛ در محاسبه یا تطبیق هویت نقشی ندارند."
    output_path: Path | None = None
    if args.output:
        output_path = write_path_output(result, args.output)
    if args.quiet:
        suffix = f"؛ ذخیره شد: {output_path}" if output_path else ""
        print(f"مسیر یافت شد: {result['hop_count']} گام، هزینهٔ {result['total_cost']:.8g}{suffix}")
    else:
        print("مسیر جهت‌دار:")
        print(" → ".join(f"{node} ({aliases[node]})" if node in aliases else node for node in result["nodes"]))
        _table("جزئیات یال‌ها", ["مبدأ", "نام مستعار", "مقصد", "نام مستعار", "هزینه", "شدت تجمیعی", "platform", "relation"], [
            (hop["source"], hop["source_alias"], hop["target"], hop["target_alias"], f"{hop['cost']:.8g}", f"{hop['aggregated_intensity']:.8g}", ", ".join(hop["platforms"]), ", ".join(hop["relations"]))
            for hop in result["hops"]
        ], _color_enabled(args))
        print(result["notice"])
        if output_path:
            print(f"مسیر ذخیره شد: {output_path}")
        _print_warnings((*dataset.warnings, *graph_data.graph_warnings), _color_enabled(args), False)
    return 0


def _handle_export(args: argparse.Namespace) -> int:
    _prevent_input_overwrite(args.input, [args.output])
    dataset = _load(args)
    filters = _filters(args)
    if Path(args.output).suffix and Path(args.output).suffix.lower() != f".{args.format}":
        raise InputDataError(f"پسوند فایل خروجی باید با --format {args.format} سازگار باشد.")
    selected = _filter_interactions_for_export(dataset.interactions, filters)
    output_path = export_interactions(selected, args.output, args.format)
    if args.quiet:
        print(f"{len(selected)} تعامل صادر شد: {output_path}")
    else:
        print(_ansi(f"✓ {len(selected)} تعامل صادر شد: {output_path}", "32", _color_enabled(args)))
        _print_warnings(dataset.warnings, _color_enabled(args), False)
    return 0


def _handle_profile_list(args: argparse.Namespace) -> int:
    aliases = read_aliases(args.file, allow_missing=True)
    if args.quiet:
        print(f"{len(aliases)} نام مستعار در {Path(args.file).name}")
    else:
        _table("نام‌های مستعار محلی", ["شناسهٔ گره", "نام مستعار"], sorted(aliases.items()), _color_enabled(args))
        print("این برچسب‌ها فقط محلی‌اند و هویت یا ارتباط میان پلتفرم‌ها را اثبات نمی‌کنند.")
    return 0


def _handle_profile_set(args: argparse.Namespace) -> int:
    node = normalize_node_id(args.node, "--node")
    aliases = read_aliases(args.file, allow_missing=True)
    aliases[node] = args.alias
    path = write_aliases(args.file, aliases)
    if args.quiet:
        print(f"نام مستعار ذخیره شد: {node} در {path.name}")
    else:
        print(f"نام مستعار ذخیره شد: {node} → {args.alias} در {path.name}")
    return 0


def _handle_profile_remove(args: argparse.Namespace) -> int:
    node = normalize_node_id(args.node, "--node")
    aliases = read_aliases(args.file)
    if node not in aliases:
        raise InputDataError(f"برای گره {node} نام مستعاری در پروفایل وجود ندارد.")
    del aliases[node]
    path = write_aliases(args.file, aliases)
    if args.quiet:
        print(f"نام مستعار حذف شد: {node} از {path.name}")
    else:
        print(f"نام مستعار گره حذف شد: {node} از {path.name}")
    return 0


def _filter_interactions_for_export(interactions: Sequence[Any], filters: Filters) -> list[Any]:
    platforms = {value.lower() for value in filters.platforms}
    relations = set(filters.relations)
    return [
        item for item in interactions
        if (not platforms or item.platform.lower() in platforms)
        and (not relations or item.relation in relations)
        and (filters.start_time is None or item.timestamp >= filters.start_time)
        and (filters.end_time is None or item.timestamp <= filters.end_time)
    ]


def _configure_unicode_output() -> None:
    """چاپ فارسی را در کنسول‌های قدیمی Windows با UTF-8 سازگار می‌کند."""
    for stream in (sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        encoding = (getattr(stream, "encoding", None) or "").lower().replace("-", "")
        if callable(reconfigure) and encoding not in {"utf8", "utf8sig"}:
            try:
                reconfigure(encoding="utf-8", errors="replace")
            except (OSError, ValueError):
                pass


def main(argv: Sequence[str] | None = None) -> int:
    _configure_unicode_output()
    parser = build_parser()
    args: argparse.Namespace | None = None
    try:
        args = parser.parse_args(argv)
        if args.command is None:
            parser.print_help()
            return 0
        return args.handler(args)
    except CliArgumentError:
        print("فرمان یا گزینه نامعتبر است. برای دیدن گزینه‌های مجاز از --help استفاده کنید.", file=sys.stderr)
        return 2
    except (OsintGraphError, OSError, ValueError) as exc:
        if args and args.debug:
            traceback.print_exc()
        else:
            print(f"خطا: {exc}", file=sys.stderr)
            print("برای راهنمای دستور از --help استفاده کنید؛ نمونهٔ ورودی: python -m osint_graph.cli validate --input sample.json", file=sys.stderr)
        return 2
    except Exception as exc:
        if args and args.debug:
            traceback.print_exc()
        else:
            print(f"خطای اجرایی: {exc}", file=sys.stderr)
            print("برای جزئیات فنی گزینهٔ --debug را اضافه کنید.", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())

