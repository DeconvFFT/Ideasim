"""The fixed numbers of the crates.io frame (frame sections 1, 3 and 4) and the owner's answers to its section 11.

Inclusion rules live in rules_v2.py. Everything here is recorded in selection.json on every run.
"""
SEED = 20261216                      # page-time draws and the Stage B order; the pilot used 20261215
STAGE_B_SALT = f"{SEED}:"            # Stage B order: sha256("20261216:" + name)
LISTING_URL = "https://crates.io/api/v1/crates?sort=new&per_page=100&seek={token}"
SEEK_TIE = 2_147_483_647             # second member of the seek token, as the pilot's seek.py

STAGE_A_MIN_DOWNLOADS = 500          # listing all-time downloads that make a crate a Stage A check
TARGET_CASES = 90                    # stop after the page on which eligible y = 1 crates reach this
CORE_PAGES = 120                     # page cap in the core window
EXTEND_BELOW = 60                    # after CORE_PAGES, fewer eligible successes than this triggers the extension
EXTENSION_PAGES = 120                # further pages after the extension (part 1 reading; see HANDOFF / slice note)
CONTROL_RATIO = (6, 5)               # Stage B: controls_k >= 1.2 * cases_k, kept as a fraction
FINAL_MAX_CASES = 90                 # final draw: scale n_k down if the cases add up to more than this

USER_AGENT = "ideasim-backtest/1.0 (+https://github.com/DeconvFFT/Ideasim)"
CRATES_INTERVAL_S = 1.0              # crates.io crawler policy: one request per second
GH_INTERVAL_S = 2.0                  # GitHub search: at most 30 calls a minute
