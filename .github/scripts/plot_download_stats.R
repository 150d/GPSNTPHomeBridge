#!/usr/bin/env Rscript

suppressPackageStartupMessages({
  library(ggplot2)
  library(xkcd)
  library(showtext)
  library(patchwork)
})

args <- commandArgs(trailingOnly = TRUE)
if (length(args) < 3) stop("usage: plot_download_stats.R <in.csv> <out.png> <font.ttf>")
in_csv <- args[1]; out_png <- args[2]; font_ttf <- args[3]

font_add("xkcd", font_ttf)
showtext_auto()
showtext_opts(dpi = 150)

BLUE <- "#2a78d6"
INK <- "#52514e"

d <- read.csv(in_csv, stringsAsFactors = FALSE)
d <- d[order(d$date), ]
d$x <- seq_len(nrow(d))

base_theme <- theme_xkcd() +
  theme(text = element_text(family = "xkcd", size = 12))

x_scale <- scale_x_continuous(breaks = d$x, labels = d$date)
x_range <- c(0.5, nrow(d) + 0.5)

p1 <- ggplot(d, aes(x = x, y = downloads)) +
  geom_line(colour = BLUE, linewidth = 1) +
  geom_point(colour = BLUE, size = 2.5) +
  geom_text(data = d[nrow(d), ], aes(label = downloads), vjust = -1,
            family = "xkcd", size = 4, colour = BLUE) +
  x_scale +
  xkcdaxis(xrange = x_range, yrange = c(0, max(d$downloads) * 1.25)) +
  labs(title = "Cumulative downloads", x = NULL, y = NULL) +
  base_theme

p2 <- ggplot(d, aes(x = x, y = weekly_new)) +
  geom_col(fill = BLUE, width = 0.6) +
  geom_text(aes(label = weekly_new), vjust = -0.7, family = "xkcd", size = 4,
            colour = INK) +
  x_scale +
  xkcdaxis(xrange = x_range, yrange = c(0, max(1, d$weekly_new) * 1.25)) +
  labs(title = "New downloads per week", x = NULL, y = NULL) +
  base_theme

plot <- p1 / p2 +
  plot_annotation(
    caption = paste("GitHub release asset downloads as of", max(d$date)),
    theme = theme(plot.caption = element_text(family = "xkcd", size = 10, colour = INK))
  )

ggsave(out_png, plot, width = 11, height = 9.5, dpi = 150, bg = "white")
cat("wrote", out_png, "\n")
