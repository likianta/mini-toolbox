import re
import requests
import streamlit as st
import streamlit_canary as sc
import typing as t
from lk_utils import fs
from lk_utils import now

st.set_page_config('PyPI Latest Package')

state = sc.get_state(
    lambda: {
        'history': fs.load(fs.xpath('_history_st.json'), default={}),
        'history_changed': False,
    },
    version=7
)


def main() -> None:
    cols = st.columns((5, 3, 2), vertical_alignment='bottom')
    with cols[2]:
        debug = st.toggle('Debug')
    with cols[1]:
        force_refresh = st.button(
            'Force refresh', type='primary', use_container_width=True
        )
    with cols[0]:
        package_name = st.text_input('Input package name')
        if not package_name:
            return
    
    emphasize_name = False
    emphasize_version = False
    emphasize_query_time = False
    if package_name in state['history']:
        if force_refresh:
            if data := _fetch_online(package_name, debug):
                if (
                    data['info']['version'] ==
                    state['history'][package_name]['version']
                ):
                    state['history'][package_name]['query_time'] = now()
                    state['history_changed'] = True
                    emphasize_query_time = True
                else:
                    state['history'][package_name].update({
                        'version':
                            (ver := data['info']['version']),
                        'upload_time':
                            data['urls'][0]['upload_time'].replace('T', ' '),
                        'query_time': now(),
                        'files': (files := [
                            x['filename'] for x in data['releases'][ver]
                        ]),
                        'tags': _get_tags(package_name, ver, files)
                    })
                    state['history_changed'] = True
                    emphasize_name = True
                    emphasize_version = True
            else:
                return
        else:
            print('read from history: {}@{}'.format(
                package_name, state['history'][package_name]['version']
            ), ':v')
    else:
        if data := _fetch_online(package_name, debug):
            state['history'][package_name] = {
                'name'       : package_name,
                'version'    : (ver := data['info']['version']),
                'upload_time': data['urls'][0]['upload_time'].replace('T', ' '),
                'query_time': now(),
                'files'      : (
                    files := [x['filename'] for x in data['releases'][ver]]
                ),
                'tags'       : _get_tags(package_name, ver, files)
            }
            state['history_changed'] = True
            emphasize_name = True
            emphasize_version = True
        else:
            return
        
    def wrap(text, bold=False):
        return '**{}**'.format(text) if bold else text
        
    info = state['history'][package_name]
    st.table(
        (
            ('name', wrap(package_name, emphasize_name)),
            ('version', wrap(info['version'], emphasize_version)),
            ('upload_time', info['upload_time']),
            ('query_time', wrap(info['query_time'], emphasize_query_time)),
            ('tags', '; '.join(info['tags']))
        )
    )
    
    cols = st.columns((8, 2), vertical_alignment='bottom')
    with cols[1]:
        symbol = st.radio('Symbol form', ('`^`', '`>=`'), horizontal=True)[1:-1]
    with cols[0]:
        st.code('{} = "{}{}"'.format(
            package_name,
            symbol,
            state['history'][package_name]['version'])
        )

    if st.button('Save history', disabled=not state['history_changed']):
        fs.dump(state['history'], fs.xpath('_history_st.json'))
        st.success('Saved {} records.'.format(len(state['history'])))
        state['history_changed'] = False


def _fetch_online(package_name: str, debug: bool = False) -> t.Optional[dict]:
    response = requests.get(f'https://pypi.org/pypi/{package_name}/json')
    if response.status_code == 200:
        data = response.json()
        if debug:
            fs.dump(data, fs.xpath('_response_example.json'))
        return data
    else:
        st.error('Package not found!')
        return None


def _get_tags(
    package_name: str, version: str, files: t.List[str]
) -> t.List[str]:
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


if __name__ == '__main__':
    # strun 2013 projects/pypi_tools/latest_package_on_pypi/app_st.py
    main()
