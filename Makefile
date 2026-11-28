# qdmr-codeplug-kit: one target per radio action. Settings come from config.env (copy config.example.env).
# Tested with qdmr 0.15.1 on an AnyTone AT-D878UVII Plus (firmware 4.00) on macOS.
-include config.env
NEED_CONFIG = $(if $(RADIO),,$(error config.env missing or has no RADIO: run /codeplug-setup in Claude Code, or copy config.example.env to config.env))
CP ?= codeplug.yaml
EXPECT ?= $(CP)
STAMP := $(shell date +%Y%m%d-%H%M%S)
BK := backups/$(RADIO)-$(STAMP)
USERS := contacts/users.json
# port.sh finds the one serial port at run time; "settle" waits out the re-enumeration after each session
DMRCONF = dev=$$(./port.sh) && dmrconf -D $$dev -R $(RADIO)
SETTLE = ./port.sh settle >/dev/null

.PHONY: detect backup write check db contacts repeaters wtr lint selftest
detect:
	dev=$$(./port.sh) && dmrconf -D $$dev detect
	$(SETTLE)
# one radio session, then decode offline; the final names appear only when both succeed
backup:
	$(NEED_CONFIG)
	@mkdir -p backups
	$(DMRCONF) read $(BK)-part.dfu
	$(SETTLE)
	dmrconf -R $(RADIO) decode $(BK)-part.dfu $(BK)-part.yaml
	mv $(BK)-part.dfu $(BK).dfu && mv $(BK)-part.yaml $(BK).yaml
	shasum -a 256 $(BK).dfu
# lint first: structure rules + offline encode/decode round trip (scripts/lint.py)
write: lint
	$(NEED_CONFIG)
	dmrconf -R $(RADIO) verify $(CP)
	$(DMRCONF) --update-device-clock write $(CP)
	$(SETTLE)
# read the radio back and compare with EXPECT by name.
# `make write check` checks the read-back of that very write (one STAMP per make run).
check: backup
	python3 scripts/check.py $(EXPECT) $(BK)
# Keep the old file unless the download parses and is at least 90 per cent of the old count.
contacts:
	@mkdir -p contacts
	curl -fsSL -A qdmr -o $(USERS).part https://database.radioid.net/static/users.json
	old=$$(jq '.users|length' $(USERS) 2>/dev/null || echo 0); new=$$(jq '.users|length' $(USERS).part) && \
	  echo "RadioID users: $$old -> $$new" && [ "$$new" -gt 0 ] && [ $$((new * 10)) -ge $$((old * 9)) ] && \
	  mv $(USERS).part $(USERS)
# -i sorts nearest-first from DMR_ID; DB_LIMIT caps the count for radios with a smaller database
db:
	$(NEED_CONFIG)
	$(DMRCONF) -B $(USERS) $(if $(DMR_ID),-i $(DMR_ID)) $(if $(DB_LIMIT),-n $(DB_LIMIT)) write-db
	$(SETTLE)
# read-only: every repeater/gateway in the codeplug vs ETCC + BrandMeister (no radio needed)
repeaters:
	python3 scripts/repeater_check.py $(CP)
# read-only: UK business-radio licences near home that no channel uses (Ofcom WTR, ~55 MB download)
wtr:
	python3 scripts/wtr_check.py $(CP)
# offline: codeplug structure rules + dmrconf verify + encode/decode/check.py round trip
lint:
	python3 scripts/lint.py $(CP)
# the kit's own pure functions; needs no config, radio or network
selftest:
	python3 scripts/selftest.py
