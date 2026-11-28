# ui.TableView

## Simple list (ListDataSource)

```python
import ui

def selected(ds):
    row = ds.selected_row            # index, -1 if none
    print('picked', ds.items[row])

ds = ui.ListDataSource(['Apples', 'Pears', 'Plums'])
ds.action = selected                 # called on selection (requires ds as delegate)
ds.delete_enabled = True             # swipe-to-delete updates ds.items
ds.move_enabled = True               # reorder in editing mode
ds.edit_action = lambda ds: print(ds.items)

tv = ui.TableView(frame=(0, 0, 320, 480), flex='WH')
tv.data_source = tv.delegate = ds
tv.name = 'Fruit'
tv.present('sheet')
```

Assigning a new list to `ds.items` reloads the table automatically (safest: build a new list and reassign rather than mutating in place).
Items may be dicts: `{'title': 'Apples', 'image': 'test:Pythonista', 'accessory_type': 'disclosure_indicator'}`; accessory types `'none' 'checkmark' 'detail_button' 'detail_disclosure_button' 'disclosure_indicator'`. Also: `font, text_color, highlight_color, number_of_lines, accessory_action, tapped_accessory_row`.

## Custom data source / delegate

```python
class Source:
    def __init__(self, rows): self.rows = rows
    def tableview_number_of_sections(self, tv): return 1
    def tableview_number_of_rows(self, tv, section): return len(self.rows)
    def tableview_cell_for_row(self, tv, section, row):
        cell = ui.TableViewCell('subtitle')        # 'default' | 'subtitle' | 'value1' | 'value2'
        cell.text_label.text = self.rows[row]['title']
        cell.detail_text_label.text = self.rows[row]['sub']
        cell.accessory_type = 'disclosure_indicator'
        return cell
    def tableview_title_for_header(self, tv, section): return 'Section'
    def tableview_can_delete(self, tv, section, row): return True
    def tableview_can_move(self, tv, section, row): return False
    def tableview_delete(self, tv, section, row):
        del self.rows[row]; tv.delete_rows([row])
    def tableview_move_row(self, tv, fs, fr, ts, tr): pass
    # delegate methods (can live on the same object):
    def tableview_did_select(self, tv, section, row): pass
    def tableview_did_deselect(self, tv, section, row): pass
    def tableview_title_for_delete_button(self, tv, section, row): return 'Delete'
    def tableview_accessory_button_tapped(self, tv, section, row): pass
```

All methods are optional; return values are required synchronously (never `@ui.in_background` these). For slow work triggered by `tableview_did_select`, call a separate `@ui.in_background` function from it.

TableView attrs/methods: `row_height, separator_color, editing, set_editing(flag, animated), allows_selection, allows_multiple_selection, allows_selection_during_editing, allows_multiple_selection_during_editing, selected_row (section,row), selected_rows, reload() / reload_data(), insert_rows(rows), delete_rows(rows)` (row = int or `(section, row)`; data source counts must already match).

TableViewCell: `text_label, detail_text_label (None in 'default' style), image_view, content_view (add custom subviews here), accessory_type, selectable, selected_background_view`.
