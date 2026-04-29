import atexit
import streamlit as st
import streamlit_canary as sc
from collections import deque
from lk_utils import fs
from lk_utils import dedent
from os.path import realpath

if not (_state := sc.init_state(version=6)):
    _state.update({
        'source_history'    : deque(maxlen=20),
        'source_input_cache': '',
        'target_history'    : deque(maxlen=20),
        'target_input_cache': '',
    })
    
    # FIXME
    @atexit.register
    def _save_history():
        if all(_state.values()):
            print('saving history')
            plain_dict = {
                'source_history'    : list(_state['source_history']),
                'source_input_cache': _state['source_input_cache'],
                'target_history'    : list(_state['target_history']),
                'target_input_cache': _state['target_input_cache'],
            }
            fs.dump(plain_dict, fs.xpath('.history.json'))
        else:
            print('no history to save')


def main() -> None:
    st.set_page_config('Make Symlink', layout='wide')
    st.title('Make Symlink')

    with st.container(horizontal=True, vertical_alignment='bottom'):
        place1 = st.empty()
        with st.popover('Select from history'):
            src_sel = st.radio(
                'Select source from history',
                ('(None)', *sorted(_state['source_history'])),
            )
        with place1:
            path_i = sc.path_input(
                'Source path',
                _state['source_input_cache'] if src_sel == '(None)' else src_sel
            )

    with st.container(horizontal=True, vertical_alignment='bottom'):
        place1 = st.empty()
        with st.popover('Select from history'):
            tgt_sel = st.radio(
                'Select target from history',
                ('(None)', *sorted(_state['target_history'])),
            )
        with place1:
            path_o = sc.path_input(
                'Target path',
                _state['target_input_cache'] if tgt_sel == '(None)' else tgt_sel
            )

    # status = ('Not ready.', 'red')
    if path_o:
        if fs.exist(path_o):
            if fs.islink(path_o):
                if fs.normpath(realpath(path_o)) == path_i:
                    status = ('Already linked.', 'green')
                else:
                    status = ('Unmatched link, can be overwritten.', 'yellow')
            else:
                if fs.basename(path_o) == fs.basename(path_i):
                    status = ('Non-link-type target.', 'red')
                else:
                    path_o = '{}/{}'.format(path_o, fs.basename(path_i))
                    status = ('Ready.', 'green')
        else:
            assert fs.exist(fs.parent(path_o))
            status = ('Ready.', 'green')
    else:
        status = ('Paramaters unfilled.', 'red')
    # print(status, ':v')
    
    if path_i and path_o:
        st.info(dedent(
            '''
            **Preview**
            
            :maple_leaf: :red[{}]
    
            :four_leaf_clover: :green[{}]
            '''.format(path_i, path_o)
        ))
    
    if sc.long_button(
        'Make link',
        type='primary',
        disabled=not path_o or fs.exist(path_o),
    ):
        print('symlink: {} -> {}'.format(path_i, path_o), ':r2')
        fs.make_link(path_i, path_o, True)
        
        if path_i not in _state['source_history']:
            _state['source_history'].append(path_i)
        if path_o not in _state['target_history']:
            _state['target_history'].append(path_o)
        
        st.rerun()
    
    # {
    #     'green': st.success,
    #     'yellow': st.warning,
    #     'red': st.error,
    # }[status[1]](status[0])


if __name__ == '__main__':
    # strun 2009 projects/mklink_gui/app.py
    main()
