from . import plots, sweep

classes = (*sweep.classes, *plots.classes)


def register() -> None:
    plots.register()


def unregister() -> None:
    plots.unregister()
