"""Which frame of a clip shows when. Kept free of the drawing libraries, so it is tested wherever the page is."""


def there_and_back(i: int, n: int) -> int:
    """Which of n frames shows at step i when they play forwards and backwards for ever, neither end shown twice."""
    if n < 2:
        return 0
    i %= 2 * (n - 1)
    return min(i, 2 * (n - 1) - i)
