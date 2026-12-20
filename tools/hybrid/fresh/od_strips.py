"""F10b. Восстановление только по безымянным горизонтальным интервалам."""
import shapely


def reconstruct(data, merge):
    if set(data) != {'bounds', 'layers'}:
        raise ValueError('Ожидались только границы стены и горизонтальные срезы')
    lo, hi = data['bounds']
    layers = data['layers']
    heights = [z for z, _ in layers]
    if heights != sorted(set(heights)) or lo >= hi:
        raise ValueError('Нарушен порядок сечений')
    levels = [lo-1e-6, *heights, hi+1e-6]
    if levels != sorted(set(levels)):
        raise ValueError('Срез за габаритом')
    parts = []
    for i, (z, spans) in enumerate(layers, 1):
        a = max(lo, (levels[i-1]+z)/2)
        b = min(hi, (levels[i+1]+z)/2)
        for left, right in spans:
            if right <= left:
                raise ValueError('Некорректный разрыв')
            parts.append(shapely.box(left, a, right, b))
    return list(shapely.get_parts(shapely.union_all(parts))) if merge else parts


def twins(heights):
    def slices(bands):
        def scan(z):
            return [[1., 2.]] if any(low < z < high for low, high in bands) else []
        return dict(bounds=[0., 3.], layers=[[z, scan(z)] for z in heights])
    return slices([(.3, 2.7)]), slices([(.3, 1.5), (1.8, 2.7)])
