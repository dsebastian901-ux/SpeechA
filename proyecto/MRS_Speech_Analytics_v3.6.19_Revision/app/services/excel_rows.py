"""Append protected literal cells without rescanning worksheet dimensions."""
from openpyxl.cell import WriteOnlyCell


def append_literal_row(sheet, values, *, text_format=False):
    cells = []
    for value in values:
        cell = WriteOnlyCell(sheet, value=value)
        if isinstance(value, str):
            cell.data_type = 's'
            if text_format:
                cell.number_format = '@'
        cells.append(cell)
    sheet.append(cells)
    return tuple(cells)
