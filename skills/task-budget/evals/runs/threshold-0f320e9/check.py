from decimal import Decimal, localcontext
from policy import threshold, Budget

def check():
    assert threshold(20, 5) == 24
    assert threshold(20, '5,5%') == Decimal('24.4')
    assert threshold(100, 5) == 100
    assert threshold(0, 100) == 100
    for value in ('-1', '101', 'NaN'):
        try:
            threshold(value, 5)
        except ValueError:
            continue
        raise AssertionError(value)
    with localcontext() as ctx:
        ctx.prec = 8
        assert threshold(20, '1e-30') == Decimal('20.0000000000000000000000000000008')
        assert threshold('99.9999999999999999999999999999', 5) == Decimal('99.999999999999999999999999999905')
        assert ctx.prec == 8
        budget = Budget({'primary': {'usedPercent': 20, 'windowDurationMins': 300, 'resetsAt': 4102444800}}, '1e-30')
        assert not budget.update({'primary': {'usedPercent': 20, 'windowDurationMins': 300, 'resetsAt': 4102444800}}, 1)
    print("Threshold checks passed")

if __name__ == '__main__':
    check()
