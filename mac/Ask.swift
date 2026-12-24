import AppKit
let env=ProcessInfo.processInfo.environment
let prompt=CommandLine.arguments.dropFirst().joined(separator:" ")
let confirmation=env["SSH_ASKPASS_PROMPT"]=="confirm" || prompt.contains("yes/no")
if !confirmation, let path=env["ARBO_INPUT"] {
    let fd=Darwin.open(path,O_RDONLY | O_NONBLOCK | O_NOFOLLOW)
    var st=stat()
    guard fd>=0, fstat(fd,&st)==0, st.st_uid==getuid(), (st.st_mode & S_IFMT)==S_IFIFO else {exit(1)}
    var bytes=[UInt8](repeating:0,count:1025)
    let n=Darwin.read(fd,&bytes,1024)
    Darwin.close(fd)
    guard n>0 else {exit(1)}
    bytes[n]=10
    FileHandle.standardOutput.write(Data(bytes.prefix(n+1)))
    exit(0)
}
let app=NSApplication.shared
app.setActivationPolicy(.accessory)
let alert=NSAlert()
alert.messageText="Arborescence · "+(env["ARBO_TARGET"] ?? "SSH")
alert.informativeText=prompt
let field=NSSecureTextField(frame:NSRect(x:0,y:0,width:340,height:25))
if !confirmation {
    alert.accessoryView=field
    alert.window.initialFirstResponder=field
}
alert.addButton(withTitle:confirmation ? "Faire confiance":"Connexion")
alert.addButton(withTitle:"Annuler").keyEquivalent="\u{1b}"
app.activate(ignoringOtherApps:true)
guard alert.runModal() == .alertFirstButtonReturn else {exit(1)}
print(confirmation ? "yes":field.stringValue)
