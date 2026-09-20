import streamlit as st
import streamlit_canary as sc
from lk_utils import dedent
from lk_utils import fs

state = sc.init_state(
    lambda: {
        # 'history': fs.load(fs.here('_history.json'), default=[]),
        'history': [],
        'source_input_cache': '',
        'target_input_cache': '',
    },
    version=9,
)


def main() -> None:
    st.set_page_config('Make Symlink', layout='centered')
    st.title('Make Symlink')

    # row1 = sc.row('bottom')
    # row2 = sc.row('bottom')
    # row3 = st.empty()

    with sc.row('bottom'):
        place1 = st.empty()
        place2 = st.empty()

        with place2:
            if x := st.menu_button(
                'History',
                options=state['history'] or ('',),
                disabled=not state['history'],
                key='_:history:0:{}'.format(len(state['history'])),
                width=200,
            ):
                state['source_input_cache'] = x
        with place1:
            path_i = st.text_input(
                'Source path', state['source_input_cache']
            ).replace('\\', '/')

    with sc.row('bottom'):
        place1 = st.empty()
        place2 = st.empty()

        with place2:
            if x := st.menu_button(
                'History',
                options=state['history'] or ('',),
                disabled=not state['history'],
                key='_:history:1:{}'.format(len(state['history'])),
                width=200,
            ):
                state['target_input_cache'] = x
        with place1:
            path_o_origin = st.text_input(
                'Target path', state['target_input_cache']
            ).replace('\\', '/')
            if path_o_origin:
                if fs.exist(path_o_origin):
                    if path_i:
                        path_o = '{}/{}'.format(
                            path_o_origin, fs.basename(path_i)
                        )
                    else:
                        path_o = ''
                else:
                    path_o = path_o_origin
            else:
                path_o = ''

    # status = ('Not ready.', 'red')
    # if path_o:
    #     if fs.exist(path_o):
    #         if fs.islink(path_o):
    #             if fs.normpath(realpath(path_o)) == path_i:
    #                 status = ('Already linked.', 'green')
    #             else:
    #                 status = ('Unmatched link, can be overwritten.', 'yellow')
    #         else:
    #             if fs.basename(path_o) == fs.basename(path_i):
    #                 status = ('Non-link-type target.', 'red')
    #             else:
    #                 path_o = '{}/{}'.format(path_o, fs.basename(path_i))
    #                 status = ('Ready.', 'green')
    #     else:
    #         assert fs.exist(fs.parent(path_o))
    #         status = ('Ready.', 'green')
    # else:
    #     status = ('Paramaters unfilled.', 'red')
    # print(status, ':v')

    if path_i and path_o:
        st.info(
            dedent(
                """
                **Preview**
                
                :maple_leaf: :red[{}]
        
                :four_leaf_clover: :green[{}]
                """.format(path_i, path_o)
            )
        )

    with sc.row():
        if st.button(
            'Make link',
            type='primary',
            disabled=not path_o or fs.exist(path_o),
            width='stretch',
        ):
            print('symlink: {} -> {}'.format(path_i, path_o), ':r2')
            fs.make_link(path_i, path_o, True)

            if path_i not in state['history']:
                state['history'].append(path_i)
            if path_o_origin not in state['history']:
                state['history'].append(path_o_origin)
            if len(state['history']) > 20:
                state['history'].pop(0)
            state['history'].sort()

            st.rerun()

        if st.button('Save history', width=200):
            fs.dump(state['history'], fs.here('_history.json'))
            st.toast('Saved {} records'.format(len(state['history'])))

    # {
    #     'green': st.success,
    #     'yellow': st.warning,
    #     'red': st.error,
    # }[status[1]](status[0])


if __name__ == '__main__':
    # strun 2009 projects/mklink_gui/app.py
    main()
