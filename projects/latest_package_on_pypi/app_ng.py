import re
import requests
import typing as tp
from functools import partial
from lk_utils import fs
from lk_utils import now
from nicegui import ui
from random import randint


class State:
    def __init__(self):
        self.demo_mode = False
        # self.force_refresh = False
        self.package_name = ''
        self.table_place = None

state = State()
history = fs.load(fs.xpath('_history_ng.json'), default={'_revision_number': 0})
# history = {'_revision_number': 0}
origin_revision_number = history['_revision_number']


def main():
    with ui.row(align_items='center'):
        (
            ui.input('Input package name')
            .bind_value(state, 'package_name')
            .on('keydown.enter', _show_package_info)
        )
        ui.button('Force refresh', on_click=partial(_show_package_info, True))
        ui.button('Save history', on_click=_save_history)
        ui.switch('Demo mode').bind_value(state, 'demo_mode')
    state.table_place = ui.column()
    ui.run(port=3000)


def _save_history():
    global origin_revision_number
    if history['_revision_number'] != origin_revision_number:
        fs.dump(history, fs.xpath('_history_ng.json'))
        origin_revision_number = history['_revision_number']
        ui.notify('Dumped {} records.'.format(len(history) - 1))
    else:
        ui.notify(
            'History has no change (rev@{}).'.format(origin_revision_number)
        )


def _show_package_info(force_refresh=False):
    if pkg_name := state.package_name:
        emphase_name = False
        emphase_version = False
        # emphase_utime = False
        emphase_qtime = False
        
        if state.demo_mode:
            info = {
                'name' : pkg_name,
                'version': '{}.{}.{}'.format(
                    randint(1, 9), randint(1, 9), randint(1, 9)
                ),
                'upload_time': '{}-{}-{} {}:{}:{}'.format(
                    randint(2010, 2026),
                    randint(1, 12),
                    randint(1, 28),
                    randint(0, 23),
                    randint(0, 59),
                    randint(0, 59),
                ),
                'query_time': now(),
                'files': (),
                'tags': ('any', 'py3'),
            }
            emphase_name = True
            emphase_version = True
            emphase_qtime = True
        else:
            if pkg_name in history:
                if force_refresh:
                    data = _fetch_online(pkg_name)
                    if (
                        data['urls'][0]['upload_time'].replace('T', ' ') ==
                        history[pkg_name]['upload_time']
                    ):
                        history[pkg_name]['query_time'] = now()
                        history['_revision_number'] += 1
                        emphase_qtime = True
                    else:
                        # noinspection PyTypeChecker
                        history[pkg_name] = {
                            'name'       : pkg_name,
                            'version'    : (ver := data['info']['version']),
                            'upload_time':
                                data['urls'][0]['upload_time'].replace('T', ' '),
                            'query_time' : now(),
                            'files'      : (
                                filenames :=
                                [x['filename'] for x in data['releases'][ver]]
                            ),
                            'tags'       : _get_tags(pkg_name, ver, filenames),
                        }
                        history['_revision_number'] += 1
                        emphase_name = True
                        emphase_version = True
                else:
                    print('read from history', pkg_name, ':v')
            else:
                data = _fetch_online(pkg_name)
                # noinspection PyTypeChecker
                history[pkg_name] = {
                    'name'       : pkg_name,
                    'version'    : (ver := data['info']['version']),
                    'upload_time':
                        data['urls'][0]['upload_time'].replace('T', ' '),
                    'query_time': now(),
                    'files'      : (
                        filenames :=
                        [x['filename'] for x in data['releases'][ver]]
                    ),
                    'tags'       : _get_tags(pkg_name, ver, filenames),
                }
                history['_revision_number'] += 1
                emphase_name = True
                emphase_version = True
            info = history[pkg_name]
            print(info, ':v2l')
    else:
        raise Exception('package not defined!')
    
    def wrap(text, bold=False):
        return '<b>{}</b>'.format(text) if bold else text
    
    # show info on the ui
    state.table_place.clear()
    with state.table_place:
        ui.table(
            # columns=[
            #     {'name': 'myfield', 'label': 'Field', 'align': 'left'},
            #     {'name': 'myvalue', 'label': 'Value', 'align': 'left'},
            # ],
            rows=[
                {'field': 'name',
                 'value2': wrap(info['name'], emphase_name)},
                {'field': 'version',
                 'value2': wrap(info['version'], emphase_version)},
                {'field': 'upload_time',
                 'value2': info['upload_time']},
                {'field': 'query_time',
                 'value2': wrap(info['query_time'], emphase_qtime)},
                {'field': 'tags',
                 'value2': '; '.join(info['tags'])},
            ],
            # row_key='field',
        ).add_slot('body-cell-value2', '<q-td v-html="props.row.value2"></q-td>')


def _fetch_online(package_name: str) -> dict:
    response = requests.get(f'https://pypi.org/pypi/{package_name}/json')
    if response.status_code == 200:
        data = response.json()
        return data
    else:
        raise Exception('package not found!', package_name)


def _get_tags(
    package_name: str, version: str, files: tp.List[str]
) -> tp.List[str]:
    tags = set()
    for f in files:
        print(f, ':iv')
        x = re.match(
            r'{}-{}(?:-(.+))?(?:\.whl|\.tar\.gz|\.zip)'
            .format(package_name.replace('-', '[-_]'), version),
            f.lower()
        )
        assert x, f
        if x.group(1):
            tags.update(x.group(1).split('-'))
    if 'none' in tags:
        tags.remove('none')
    return sorted(tags)


if __name__ in ('__main__', '__mp_main__'):
    main()
