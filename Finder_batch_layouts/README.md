# FlashForge Finder batch layouts — GitHub latest v6

Source: [YokozeGacha_Flowerpot v6](https://github.com/furuhashilab/YokozeGacha_Flowerpot/tree/21ef3e4cdc46d175a9f5c1fd41d47cea19e0abfa/v6)
Source commit: `21ef3e4cdc46d175a9f5c1fd41d47cea19e0abfa` (main at time of analysis)

## Files

- `Finder_v6_4up.3mf`: recommended starting layout. Four separate instances, 5 mm model-to-model bounding-box spacing. The part envelope is about 115.9 × 108.1 mm; when centered on 140 × 140 mm, edge margins are about 12.1 mm and 15.9 mm.
- `Finder_v6_5up_candidate.3mf`: five-instance experimental layout. The XY convex-hull projections fit with 5 mm edge margins, but their closest projected contour clearance is only 0.69 mm. This is not the production recommendation; use only after checking the FlashPrint preview and a supervised trial.

## Verified model

The downloaded latest v6 3MF mesh measures 55.438 × 51.561 × 47.842 mm. Finder's nominal build volume is 140 × 140 × 140 mm. The v6 README states that v6 has not yet been physically printed; its design checks report 45° overhangs and a 3 mm drain-channel bridge.

## FlashPrint starting setup

1. Open a layout in FlashPrint 5 and select the original FlashForge Finder machine type.
2. Confirm the build-plate preview shows every copy inside the 140 × 140 mm area.
3. Start with PLA, 0.4 mm nozzle, 0.20 mm layer height, supports off, raft off, and brim off. The model has a flat base and 1859.4 mm² bed contact in its check report; enable a small brim only if first-layer adhesion needs it.
4. Preview the 3 mm drain-channel bridges and engraved lettering before exporting the Finder job file.

These are layout files, not sliced printer files. They contain no tested Finder profile or G-code. Geometry/layout validation is not a physical print test.
## GitHub上の配置プレビュー

下図はv6メッシュのXY投影外形を、3MF内の配置位置に重ねた上面図です。造形物の最大投影形状を示すための図で、スライサーのツールパスやヘッドクリアランスの検証結果ではありません。

### 4個配置（推奨）

![Finder v6 4個配置プレビュー](previews/finder_v6_4up.png)

### 5個配置（試験用）

![Finder v6 5個配置プレビュー](previews/finder_v6_5up.png)
