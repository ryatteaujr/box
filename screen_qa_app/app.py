from dpi import set_process_dpi_awareness


set_process_dpi_awareness()

from ui import ScreenQAApp


def main() -> None:
    app = ScreenQAApp()
    app.mainloop()


if __name__ == "__main__":
    main()
