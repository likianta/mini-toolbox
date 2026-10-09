import os
import streamlit_canary as sc
import sys
from streamlit_canary import components_v3 as v3
from lk_utils import dedent
from lk_utils import fs
from neoprint import print


def main() -> None:
    v3.PageTitle('Make Symlink', horizontal_alignment='center')

    history = fs.load(
        fs.here('_history.json'), default={'source': [], 'target': []}
    )

    with v3.PathInputPopup(
        'Source path',
        start_directory='C:/Likianta/workspace/dev.master.likianta',
        selection_mode='single',
        input_history=history['source'],
    ) as src_inp:
        pass
    with v3.PathInputPopup(
        'Target path',
        start_directory='C:/Likianta/workspace/dev.master.likianta',
        selection_mode='single',
        input_history=history['target'],
    ) as tgt_inp:
        pass

    path_i = sc.Property('')
    path_o = sc.Property('')
    path_i.bind(src_inp.value)
    path_o.bind((src_inp.value, tgt_inp.value), lambda x: _resolve_path_o(*x))

    # preview
    with v3.Info(
        sc.bind(
            (path_i, path_o),
            lambda x: dedent(
                """
                **Preview**

                :maple_leaf: :red[{}]

                :four_leaf_clover: :green[{}]
                """.format(*x)
            ),
        ),
        visible=sc.bind((path_i, path_o), lambda x: all(x)),
    ):
        pass

    linkable = sc.Property(False)
    linkable.bind((path_i, path_o), lambda x: _check_linkable(*x))
    with v3.Row():
        with v3.Button(
            'Make link',
            # type='primary',
            type=sc.bind(linkable, lambda x: 'primary' if x else 'secondary'),
            width='stretch',
            enabled=sc.bind(linkable),
        ) as btn:

            @btn.on_click
            def _():
                print(
                    'symlink: {} -> {}'.format(path_i.get(), path_o.get()),
                    ':r2',
                )
                fs.make_link(path_i.get(), path_o.get(), True)
                path_o.on_change.emit()
                save_btn.enabled.set(True)

        with v3.Button('Save history', enabled=False, width=200) as save_btn:

            @save_btn.on_click
            def _save_history():
                history = {
                    'source': src_inp.input_history.get() or [],
                    'target': tgt_inp.input_history.get() or [],
                }
                fs.dump(history, fs.here('_history.json'))
                sc.toast(
                    'Saved {} records'.format(
                        len(history['source'])
                        + len(history['target'])
                    )
                )


def _check_linkable(path_i: str, path_o: str) -> bool:
    if path_i and path_o:
        if fs.exist(path_o):
            if fs.basename(path_o) == fs.basename(path_i):
                return False
            elif fs.normpath(os.path.realpath(path_o)) == path_i:
                return False
            else:
                return True
        else:
            return True
    else:
        return False


def _resolve_path_o(path_i: str, path_o: str) -> str:
    if path_o:
        if fs.exist(path_o):
            if path_i:
                if fs.basename(path_o) == fs.basename(path_i):
                    return ''
                # elif fs.normpath(os.path.realpath(path_o)) == path_i:
                #     return ''
                else:
                    return '{}/{}'.format(path_o, fs.basename(path_i))
            else:
                return ''
        else:
            return path_o
    else:
        return ''


if __name__ == '__main__':
    # python -m projects.mklink_gui.app2
    # python -m test.rewrite_third_party_projects.mklink_gui_copy.app2 2209
    sc.run(main, port=2009 if len(sys.argv) == 1 else int(sys.argv[1]))
