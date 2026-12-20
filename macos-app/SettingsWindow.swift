import Cocoa

// ==============================================================================
// Welcome & settings window: one toolbar tab per topic, a shared footer below
// ==============================================================================

enum SettingsTab: String, CaseIterable {
    case credits, league, display, alerts

    var title: String { rawValue.capitalized }

    var symbol: String {
        switch self {
        case .league: return "person.3"
        case .display: return "display"
        case .alerts: return "bell"
        case .credits: return "info.circle"
        }
    }

    var identifier: NSToolbarItem.Identifier { NSToolbarItem.Identifier(rawValue) }
}

/// "i" button that shows its help text while the mouse is over it, or on click.
/// Not a plain tooltip, because tooltips appear late and the window floats above their level.
final class InfoButton: NSButton {
    private let helpText: String
    private var popover: NSPopover?
    var isShowingHelp: Bool { popover?.isShown ?? false }

    init(_ helpText: String) {
        self.helpText = helpText
        super.init(frame: .zero)
        image = NSImage(systemSymbolName: "info.circle", accessibilityDescription: "Info")
        isBordered = false
        imagePosition = .imageOnly
        contentTintColor = .secondaryLabelColor
        target = self
        action = #selector(showHelp)
        setAccessibilityLabel("Info")
        setAccessibilityHelp(helpText)
        setContentHuggingPriority(.required, for: .horizontal)
        addTrackingArea(NSTrackingArea(rect: .zero, options: [.mouseEnteredAndExited, .activeAlways, .inVisibleRect], owner: self))
    }

    required init?(coder: NSCoder) { fatalError("init(coder:) is not used") }

    override func mouseEntered(with event: NSEvent) { showHelp() }
    override func mouseExited(with event: NSEvent) { hideHelp() }

    override func viewDidHide() {
        super.viewDidHide()
        hideHelp()
    }

    @objc private func showHelp() {
        guard window != nil, !isShowingHelp else { return }
        let label = NSTextField(wrappingLabelWithString: helpText)
        label.font = .systemFont(ofSize: 12)
        label.isSelectable = false
        let maxSize = NSSize(width: 260, height: CGFloat.greatestFiniteMagnitude)
        let textSize = label.sizeThatFits(maxSize)
        label.preferredMaxLayoutWidth = ceil(textSize.width)
        label.translatesAutoresizingMaskIntoConstraints = false

        let content = NSView()
        content.addSubview(label)
        NSLayoutConstraint.activate([
            label.widthAnchor.constraint(equalToConstant: ceil(textSize.width)),
            label.topAnchor.constraint(equalTo: content.topAnchor, constant: 10),
            label.bottomAnchor.constraint(equalTo: content.bottomAnchor, constant: -10),
            label.leadingAnchor.constraint(equalTo: content.leadingAnchor, constant: 12),
            label.trailingAnchor.constraint(equalTo: content.trailingAnchor, constant: -12)
        ])
        let controller = NSViewController()
        controller.view = content

        let popover = NSPopover()
        popover.contentViewController = controller
        popover.behavior = .semitransient
        popover.animates = false
        popover.show(relativeTo: bounds, of: self, preferredEdge: .maxX)
        self.popover = popover
    }

    private func hideHelp() {
        popover?.close()
        popover = nil
    }
}

extension AppDelegate: NSToolbarDelegate {
    private static let contentWidth: CGFloat = 520
    private static let labelWidth: CGFloat = 130
    private static let supportURL = "https://buymeacoffee.com/jonasbratschi"

    /// "Version 1.2.0 (57)", plus the commit for builds that aren't a release. Values come from build_mac_app.sh.
    static var versionText: String {
        let info = Bundle.main.infoDictionary ?? [:]
        let version = info["CFBundleShortVersionString"] as? String ?? "?"
        let build = info["CFBundleVersion"] as? String ?? "?"
        let devCommit = info["HUDDevCommit"] as? String ?? ""
        return "Version \(version) (\(build))" + (devCommit.isEmpty ? "" : " dev \(devCommit)")
    }

    func createSetupWindow() {
        let window = NSWindow(
            contentRect: NSRect(x: 0, y: 0, width: Self.contentWidth, height: 480),
            styleMask: [.titled, .closable],
            backing: .buffered,
            defer: false
        )
        window.delegate = self
        window.isReleasedWhenClosed = false
        setupWindow = window

        settingsTabViews = [
            .league: makeLeagueTab(),
            .display: makeDisplayTab(),
            .alerts: makeAlertsTab(),
            .credits: makeCreditsTab()
        ]

        let content = NSView()
        let footer = makeFooter()
        content.addSubview(footer)
        var constraints = [
            content.widthAnchor.constraint(equalToConstant: Self.contentWidth),
            footer.leadingAnchor.constraint(equalTo: content.leadingAnchor, constant: 20),
            footer.trailingAnchor.constraint(equalTo: content.trailingAnchor, constant: -20),
            footer.bottomAnchor.constraint(equalTo: content.bottomAnchor, constant: -16)
        ]
        // All tabs stay in the layout, so the window has the same size on each of them
        for view in settingsTabViews.values {
            view.translatesAutoresizingMaskIntoConstraints = false
            content.addSubview(view)
            constraints += [
                view.topAnchor.constraint(equalTo: content.topAnchor, constant: 20),
                view.leadingAnchor.constraint(equalTo: content.leadingAnchor, constant: 20),
                view.trailingAnchor.constraint(equalTo: content.trailingAnchor, constant: -20),
                view.bottomAnchor.constraint(lessThanOrEqualTo: footer.topAnchor, constant: -16)
            ]
        }
        NSLayoutConstraint.activate(constraints)

        let toolbar = NSToolbar(identifier: "Settings")
        toolbar.delegate = self
        toolbar.displayMode = .iconAndLabel
        toolbar.allowsUserCustomization = false
        window.toolbarStyle = .preference
        window.toolbar = toolbar

        window.contentView = content
        content.layoutSubtreeIfNeeded()
        window.setContentSize(content.fittingSize)

        restoreSettingsControls()
        refreshScreenList()
        updateAlertControls()
        selectSettingsTab(.credits)
    }

    // MARK: - Tabs

    func toolbarDefaultItemIdentifiers(_ toolbar: NSToolbar) -> [NSToolbarItem.Identifier] {
        SettingsTab.allCases.map(\.identifier)
    }

    func toolbarAllowedItemIdentifiers(_ toolbar: NSToolbar) -> [NSToolbarItem.Identifier] {
        SettingsTab.allCases.map(\.identifier)
    }

    func toolbarSelectableItemIdentifiers(_ toolbar: NSToolbar) -> [NSToolbarItem.Identifier] {
        SettingsTab.allCases.map(\.identifier)
    }

    func toolbar(_ toolbar: NSToolbar, itemForItemIdentifier itemIdentifier: NSToolbarItem.Identifier, willBeInsertedIntoToolbar flag: Bool) -> NSToolbarItem? {
        guard let tab = SettingsTab(rawValue: itemIdentifier.rawValue) else { return nil }
        let item = NSToolbarItem(itemIdentifier: itemIdentifier)
        item.label = tab.title
        item.image = NSImage(systemSymbolName: tab.symbol, accessibilityDescription: tab.title)
        item.target = self
        item.action = #selector(onSettingsTabClicked(_:))
        return item
    }

    @objc func onSettingsTabClicked(_ sender: NSToolbarItem) {
        if let tab = SettingsTab(rawValue: sender.itemIdentifier.rawValue) {
            selectSettingsTab(tab)
        }
    }

    func selectSettingsTab(_ tab: SettingsTab) {
        for (key, view) in settingsTabViews {
            view.isHidden = key != tab
        }
        setupWindow?.toolbar?.selectedItemIdentifier = tab.identifier
        setupWindow?.title = tab == .credits ? "Welcome to NFL Fantasy HUD" : tab.title
    }

    @objc func showCredits() {
        showSetupDialog()
        selectSettingsTab(.credits)
    }

    private func makeLeagueTab() -> NSView {
        let icon = NSImageView(image: NSApp.applicationIconImage)
        icon.widthAnchor.constraint(equalToConstant: 56).isActive = true
        icon.heightAnchor.constraint(equalToConstant: 56).isActive = true
        let title = NSTextField(labelWithString: "NFL Fantasy HUD")
        title.font = .systemFont(ofSize: 18, weight: .bold)
        let subtitle = secondaryLabel("Your fantasy league as a live overlay on top of any stream.\nEnter your league, pick a display and you're ready to go.")
        let header = NSStackView(views: [icon, column([title, subtitle], spacing: 3)])
        header.spacing = 12

        platformPopup = popup(["Sleeper", "ESPN Fantasy"], #selector(onPlatformChanged))

        leagueLabel = NSTextField(labelWithString: "Sleeper League ID:")
        leagueIdField = NSTextField(string: defaultLeagueID)
        leagueIdField.target = self
        leagueIdField.action = #selector(onSettingChangedLive)

        weekPopup = popup(["Live (current NFL week)"] + (1...18).map { "Week \($0)" }, #selector(onSettingChangedLive))

        return tab([
            header,
            section("Your League", [
                row("Platform:", platformPopup, info: "The service your fantasy league runs on."),
                row(leagueLabel, leagueIdField, info: "The number in the address of your league page.\n\nSleeper: sleeper.com/leagues/<League ID>\nESPN: fantasy.espn.com/football/league?leagueId=<League ID>\n\nPress Return to apply it."),
                row("Game Week:", weekPopup, info: "Live follows the current NFL week automatically. Pick a week to look at its matchups instead. After a restart the HUD is back on Live.")
            ])
        ])
    }

    private func makeDisplayTab() -> NSView {
        screenPopup = popup([], #selector(onScreenChanged))
        modePopup = popup(["Automatic", "Continuous Ticker", "Step by Step"], #selector(onSettingChangedLive))
        speedPopup = popup(["Normal (10 s)", "Fast (5 s)", "Slow (20 s)"], #selector(onSettingChangedLive))

        return tab([
            section("Screen", [
                row("Show HUD on:", screenPopup, info: "The display whose top edge shows the HUD, for example a TV or projector. The HUD lets clicks through and fades out while the mouse is over it.")
            ]),
            section("Matchups", [
                row("Layout:", modePopup, info: "Automatic: up to 3 matchups stand still, more move step by step.\n\nContinuous Ticker: all matchups roll through without stopping.\n\nStep by Step: one matchup leaves on the left while the next one enters on the right."),
                row("Speed:", speedPopup, info: "How quickly the HUD moves on to the next matchup.")
            ])
        ])
    }

    private func makeAlertsTab() -> NSView {
        let highlights = checkbox("Show big plays", isHighlightsEnabled, #selector(onHighlightsCheckboxToggled))
        highlightsCheckbox = highlights
        let sound = checkbox("Play a sound", isSoundEnabled, #selector(onSoundCheckboxToggled))
        soundCheckbox = sound
        let soundTheme = popup(["Stadium Horn", "RedZone Chime", "Touchdown Siren", "Arena Fanfare"], #selector(onSettingChangedLive))
        soundThemePopup = soundTheme

        let injuries = checkbox("Show injuries", isInjuriesEnabled, #selector(onInjuriesCheckboxToggled))
        injuriesCheckbox = injuries
        let injurySound = checkbox("Play a sound", isInjurySoundEnabled, #selector(onInjurySoundCheckboxToggled))
        injurySoundCheckbox = injurySound
        let injuryTheme = popup(["Referee Whistle", "Buzzer", "Heart Monitor Flatline", "Record Scratch"], #selector(onSettingChangedLive))
        injurySoundThemePopup = injuryTheme

        return tab([
            section("Big Plays", [
                row("", highlights, info: "Shows a card when a player from your league scores a touchdown or makes another big play."),
                row("", sound, info: "Plays the sound below with every big play. Cmd+M turns it on and off."),
                row("Sound:", soundTheme, button("Preview", #selector(onPreviewSoundClicked)), info: "The sound for big plays. Click Preview to listen to it.")
            ]),
            section("Injuries", [
                row("", injuries, info: "Shows a card when a player from your league is reported as questionable, doubtful, out or on injured reserve."),
                row("", injurySound, info: "Plays the sound below with every injury card."),
                row("Sound:", injuryTheme, button("Preview", #selector(onPreviewInjurySoundClicked)), info: "The sound for injuries. Click Preview to listen to it.")
            ])
        ])
    }

    private func makeCreditsTab() -> NSView {
        let icon = NSImageView(image: NSApp.applicationIconImage)
        icon.imageScaling = .scaleProportionallyUpOrDown
        icon.widthAnchor.constraint(equalToConstant: 96).isActive = true
        icon.heightAnchor.constraint(equalToConstant: 96).isActive = true
        let title = NSTextField(labelWithString: "NFL Fantasy HUD")
        title.font = .systemFont(ofSize: 22, weight: .bold)
        let version = secondaryLabel(Self.versionText)
        version.isSelectable = true
        let text = secondaryLabel("A live broadcast overlay for your fantasy league.\nWorks with Sleeper and ESPN, on top of any stream.")
        text.alignment = .center
        let divider = NSBox()
        divider.boxType = .separator
        divider.widthAnchor.constraint(equalToConstant: 200).isActive = true

        let stack = NSStackView(views: [
            icon, title, version, text, divider,
            link("GitHub Repository", symbol: "link", color: .controlAccentColor, #selector(openRepository)),
            link("Buy Me a Coffee (Support)", symbol: "cup.and.saucer.fill", color: .systemOrange, #selector(openSupportPage))
        ])
        stack.orientation = .vertical
        stack.spacing = 8
        stack.setCustomSpacing(2, after: title)
        stack.setCustomSpacing(14, after: version)
        stack.setCustomSpacing(16, after: text)
        stack.setCustomSpacing(16, after: divider)
        return stack
    }

    private func makeFooter() -> NSView {
        statusLabel = NSTextField(labelWithString: "Checking backend...")
        statusLabel.font = .systemFont(ofSize: 11)
        statusLabel.textColor = .secondaryLabelColor
        statusLabel.lineBreakMode = .byTruncatingTail

        launchBtn = button("Save & Close", #selector(onLaunchClicked))
        launchBtn.keyEquivalent = "\r"
        let spacer = NSView()
        spacer.setContentHuggingPriority(.init(1), for: .horizontal)
        let buttons = NSStackView(views: [button("View Logs", #selector(viewLogs)), spacer, button("Quit", #selector(quitApp)), launchBtn])

        let footer = column([statusLabel, buttons], spacing: 10)
        footer.translatesAutoresizingMaskIntoConstraints = false
        buttons.widthAnchor.constraint(equalTo: footer.widthAnchor).isActive = true
        return footer
    }

    /// Sound settings have no effect while their alert or sound is turned off
    func updateAlertControls() {
        soundCheckbox?.isEnabled = isHighlightsEnabled
        soundThemePopup?.isEnabled = isHighlightsEnabled && isSoundEnabled
        injurySoundCheckbox?.isEnabled = isInjuriesEnabled
        injurySoundThemePopup?.isEnabled = isInjuriesEnabled && isInjurySoundEnabled
    }

    // MARK: - Saved settings

    // Values of the popups in the order of their items, as the backend knows them
    static let platformKeys = ["sleeper", "espn"]
    static let modeKeys = ["auto", "ticker", "step"]
    static let speedKeys = ["normal", "fast", "slow"]
    static let soundThemeKeys = ["fox_horn", "redzone", "td_siren", "brass_fanfare"]
    static let injurySoundThemeKeys = ["whistle_blow", "buzzer_flat", "flatline", "record_scratch"]

    /// Saves everything except the game week: a week picked once would otherwise hide the live games next time.
    func saveSettings() {
        guard setupWindow != nil else { return }
        let defaults = UserDefaults.standard
        func save(_ popup: NSPopUpButton?, _ keys: [String], _ name: String) {
            if let index = popup?.indexOfSelectedItem, keys.indices.contains(index) {
                defaults.set(keys[index], forKey: name)
            }
        }
        save(platformPopup, Self.platformKeys, "platform")
        save(modePopup, Self.modeKeys, "mode")
        save(speedPopup, Self.speedKeys, "speed")
        save(soundThemePopup, Self.soundThemeKeys, "soundTheme")
        save(injurySoundThemePopup, Self.injurySoundThemeKeys, "injurySoundTheme")
        defaults.set(leagueIdField.stringValue.trimmingCharacters(in: .whitespacesAndNewlines), forKey: "leagueID")
        defaults.set(selectedScreenName, forKey: "screenName")
        defaults.set(isHighlightsEnabled, forKey: "highlightsEnabled")
        defaults.set(isSoundEnabled, forKey: "soundEnabled")
        defaults.set(isInjuriesEnabled, forKey: "injuriesEnabled")
        defaults.set(isInjurySoundEnabled, forKey: "injurySoundEnabled")
    }

    /// Settings the menus need before the window exists
    func restoreSettings() {
        let defaults = UserDefaults.standard
        func flag(_ name: String) -> Bool { defaults.object(forKey: name) as? Bool ?? true }
        isHighlightsEnabled = flag("highlightsEnabled")
        isSoundEnabled = flag("soundEnabled")
        isInjuriesEnabled = flag("injuriesEnabled")
        isInjurySoundEnabled = flag("injurySoundEnabled")
        selectedScreenName = defaults.string(forKey: "screenName")
        selectedScreenIndex = NSScreen.screens.firstIndex { $0.localizedName == selectedScreenName } ?? 0
    }

    private func restoreSettingsControls() {
        let defaults = UserDefaults.standard
        func restore(_ popup: NSPopUpButton?, _ keys: [String], _ name: String) {
            if let value = defaults.string(forKey: name), let index = keys.firstIndex(of: value) {
                popup?.selectItem(at: index)
            }
        }
        restore(platformPopup, Self.platformKeys, "platform")
        restore(modePopup, Self.modeKeys, "mode")
        restore(speedPopup, Self.speedKeys, "speed")
        restore(soundThemePopup, Self.soundThemeKeys, "soundTheme")
        restore(injurySoundThemePopup, Self.injurySoundThemeKeys, "injurySoundTheme")

        let isEspn = platformPopup.indexOfSelectedItem == 1
        leagueLabel.stringValue = isEspn ? "ESPN League ID:" : "Sleeper League ID:"
        leagueIdField.placeholderString = isEspn ? "e.g. 1162468" : nil
        if let leagueID = defaults.string(forKey: "leagueID"), isEspn || !leagueID.isEmpty {
            leagueIdField.stringValue = leagueID
        }
    }

    // MARK: - Links

    @objc func openRepository() { openInBrowser("https://github.com/\(githubRepo)") }
    @objc func openSupportPage() { openInBrowser(Self.supportURL) }

    private func openInBrowser(_ address: String) {
        guard let url = URL(string: address) else { return }
        // The window floats above everything else and would cover the browser
        setupWindow?.level = .normal
        NSWorkspace.shared.open(url)
    }

    // MARK: - Building blocks

    private func column(_ views: [NSView], spacing: CGFloat) -> NSStackView {
        let stack = NSStackView(views: views)
        stack.orientation = .vertical
        stack.alignment = .leading
        stack.spacing = spacing
        return stack
    }

    private func tab(_ views: [NSView]) -> NSView {
        let stack = column(views, spacing: 18)
        for view in views {
            view.widthAnchor.constraint(equalTo: stack.widthAnchor).isActive = true
        }
        return stack
    }

    private func section(_ title: String, _ rows: [NSView]) -> NSView {
        let heading = NSTextField(labelWithString: title)
        heading.font = .systemFont(ofSize: 13, weight: .semibold)

        let stack = column(rows, spacing: 10)
        stack.translatesAutoresizingMaskIntoConstraints = false
        let box = NSBox()
        box.boxType = .custom
        box.cornerRadius = 8
        box.borderWidth = 1
        box.borderColor = .separatorColor
        // Resolved on every drawing, as withAlphaComponent alone would keep the current light or dark color
        box.fillColor = NSColor(name: nil) { appearance in
            let isDark = appearance.bestMatch(from: [.aqua, .darkAqua]) == .darkAqua
            return isDark ? NSColor.white.withAlphaComponent(0.04) : NSColor.black.withAlphaComponent(0.03)
        }
        box.contentViewMargins = .zero
        let content = NSView()
        box.contentView = content
        content.addSubview(stack)
        NSLayoutConstraint.activate([
            stack.topAnchor.constraint(equalTo: content.topAnchor, constant: 12),
            stack.bottomAnchor.constraint(equalTo: content.bottomAnchor, constant: -12),
            stack.leadingAnchor.constraint(equalTo: content.leadingAnchor, constant: 12),
            stack.trailingAnchor.constraint(equalTo: content.trailingAnchor, constant: -12)
        ])
        for row in rows {
            row.widthAnchor.constraint(equalTo: stack.widthAnchor).isActive = true
        }

        let result = column([heading, box], spacing: 6)
        box.widthAnchor.constraint(equalTo: result.widthAnchor).isActive = true
        return result
    }

    private func row(_ label: String, _ controls: NSView..., info: String) -> NSView {
        makeRow(NSTextField(labelWithString: label), controls, info)
    }

    private func row(_ label: NSTextField, _ controls: NSView..., info: String) -> NSView {
        makeRow(label, controls, info)
    }

    private func makeRow(_ label: NSTextField, _ controls: [NSView], _ info: String) -> NSView {
        label.alignment = .right
        label.widthAnchor.constraint(equalToConstant: Self.labelWidth).isActive = true
        controls.first?.setContentHuggingPriority(.init(1), for: .horizontal)
        controls.first?.setContentCompressionResistancePriority(.defaultLow, for: .horizontal)
        if !label.stringValue.isEmpty {
            controls.first?.setAccessibilityTitleUIElement(label)
        }
        let stack = NSStackView(views: [label] + controls + [InfoButton(info)])
        stack.spacing = 8
        return stack
    }

    private func popup(_ titles: [String], _ action: Selector) -> NSPopUpButton {
        let popup = NSPopUpButton()
        popup.addItems(withTitles: titles)
        popup.target = self
        popup.action = action
        return popup
    }

    private func checkbox(_ title: String, _ isOn: Bool, _ action: Selector) -> NSButton {
        let checkbox = NSButton(checkboxWithTitle: title, target: self, action: action)
        checkbox.state = isOn ? .on : .off
        return checkbox
    }

    private func button(_ title: String, _ action: Selector) -> NSButton {
        NSButton(title: title, target: self, action: action)
    }

    private func link(_ title: String, symbol: String, color: NSColor, _ action: Selector) -> NSButton {
        let button = NSButton(title: title, target: self, action: action)
        button.isBordered = false
        button.image = NSImage(systemSymbolName: symbol, accessibilityDescription: nil)
        button.imagePosition = .imageLeading
        button.contentTintColor = color
        button.attributedTitle = NSAttributedString(string: " " + title, attributes: [
            .foregroundColor: color,
            .font: NSFont.systemFont(ofSize: 13, weight: .semibold)
        ])
        return button
    }

    private func secondaryLabel(_ text: String) -> NSTextField {
        let label = NSTextField(labelWithString: text)
        label.font = .systemFont(ofSize: 12)
        label.textColor = .secondaryLabelColor
        return label
    }
}
