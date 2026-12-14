class OsintGraphError(Exception):
    """خطای قابل‌نمایش برای کاربر CLI."""


class InputDataError(OsintGraphError):
    """ورودی قابل‌خواندن نیست یا با طرح داده سازگار نیست."""


class DependencyError(OsintGraphError):
    """یک وابستگی اختیاری یا لازم نصب نشده است."""

