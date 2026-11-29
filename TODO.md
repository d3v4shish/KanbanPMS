# UI revamp tasks

- [x] Recover the committed baseline and preserve dirty NVMe work separately.
- [x] Implement viewport fitting and column-owned card widths; validate fitting
  at five/four columns with oversized-column overflow regressions.
- [x] Compact column controls and board toolbar; preserve existing action signals.
- [x] Scroll/rescale sidebar and bound initial window/dialog geometry.
- [x] Add reproducible populated preview and capture commands.
- [x] Run baseline suite (132 passed) and revised suite (138 passed).
- [ ] Complete physical 1920×1080 desktop review at 100% and 125%, including
  panel/decorations, long names, images, wide code, and 1280×720 logical resizing.
- [ ] Complete manual CRUD, drag-and-drop, undo, import/export, archive/restore,
  backup/reopen, keyboard navigation, and dialog reachability walkthrough.
- [x] Implement scrollable long-dialog forms and aspect-preserving inline image fitting; add regressions.
- [x] Build local executable and uniquely versioned Debian preview; smoke-test bundle from /tmp.
- [x] Record serial baseline/revised startup measurements and client renders.
- [ ] Obtain physical desktop visual acceptance before release qualification.
- [ ] Clean VM install/upgrade/removal qualification; no system install yet.

Attention-system reintegration, task CLI, recurrence, sync, SQLite/event storage,
and Android are deferred. Do not confuse old prototype changes with this baseline.
