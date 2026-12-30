// Tells which of the given apps are installed and running.
ObjC.import("AppKit")

function run(identifiers) {
  return JSON.stringify(Object.fromEntries(identifiers.map((identifier) => [identifier, {
    isInstalled: !$.NSWorkspace.sharedWorkspace.URLForApplicationWithBundleIdentifier(identifier).isNil(),
    isRunning: $.NSRunningApplication.runningApplicationsWithBundleIdentifier(identifier).count > 0,
  }])))
}
