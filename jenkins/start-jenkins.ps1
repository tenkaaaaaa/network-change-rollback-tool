# Starts Jenkins natively on Windows (no Docker, no admin rights needed).
# Expects the portable Java 21 runtime and jenkins.war in D:\Jenkins.
# Open http://localhost:8080 once it says "Jenkins is fully up and running".
# Stop it by pressing Ctrl+C in this window.

$JenkinsDir = "D:\Jenkins"
$env:JENKINS_HOME = Join-Path $JenkinsDir "home"
$env:PYTHONIOENCODING = "utf-8"

& (Join-Path $JenkinsDir "jre21\bin\java.exe") `
    "-Dfile.encoding=UTF-8" `
    -jar (Join-Path $JenkinsDir "jenkins.war") `
    --httpPort=8080
