# Votustel-Dark desktop theme

`gnome-shell/gnome-shell.css` and its SVG assets are based on the Yaru-dark
GNOME Shell theme from Ubuntu's `yaru-theme-gnome-shell` package
(https://github.com/ubuntu/yaru), Copyright 2017-2018 Canonical Ltd. and
contributors, licensed under GPL-3.0-or-later. A copy of GPL-3 is in
`COPYING-GPL-3`.

The VOTUSTEL colour overrides at the end of `gnome-shell.css`, and all
VOTUSTEL logos, icons, wallpapers and the local start page, are original work
for this project. The VOTUSTEL artwork is licensed CC BY-SA 4.0. The combined
shell theme stylesheet is distributed under GPL-3.0-or-later to match its Yaru
base.

`gtk-3.0/gtk.css`, `gtk-3.0/gtk-dark.css`, `gtk-4.0/gtk.css` and
`gtk-4.0/gtk-dark.css` are VOTUSTEL wrapper stylesheets. They import the
Yaru-dark GTK stylesheet from `resource:///com/ubuntu/themes/Yaru-dark/` and
add VOTUSTEL signal-teal accent overrides. At image build time
`scripts/chroot-setup.sh` copies the installed `gtk.gresource` files from
`/usr/share/themes/Yaru-dark/gtk-3.0/` and `gtk-4.0/` next to these CSS files;
the Yaru resources remain Copyright Canonical Ltd. and contributors and
GPL-3.0-or-later. Those wrapper CSS files are distributed under
GPL-3.0-or-later to match the Yaru stylesheet they load.

This theme targets GNOME Shell 46 and GTK 3/GTK 4 on Ubuntu 24.04 LTS (noble).
It is enabled through the User Theme extension, dconf GTK theme defaults and
`/etc/gdm3/greeter.dconf-defaults`. If a future GNOME Shell release changes its
widget names, Yaru updates may be needed in the base stylesheet.
