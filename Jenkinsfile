// CI pipeline: runs on every push to GitHub (via webhook), executes the
// Python unit tests, publishes the results and posts the outcome to Webex.
// Works on a Windows Jenkins (bat) and a Linux Jenkins (sh).
// Setup guide: jenkins/SETUP.md

// Run a command with sh on Linux/macOS agents and bat on Windows agents.
def run(String unixCmd, String windowsCmd) {
    if (isUnix()) {
        sh unixCmd
    } else {
        bat windowsCmd
    }
}

pipeline {
    agent any

    triggers {
        githubPush()
    }

    options {
        timestamps()
        timeout(time: 15, unit: 'MINUTES')
    }

    environment {
        PYTHONIOENCODING = 'utf-8'
    }

    stages {
        stage('Checkout') {
            steps {
                checkout scm
            }
        }

        stage('Install dependencies') {
            steps {
                script {
                    run('''
                        python3 -m venv .venv
                        .venv/bin/python -m pip install --quiet --upgrade pip
                        .venv/bin/python -m pip install --quiet -r requirements.txt
                    ''', '''
                        python -m venv .venv
                        .venv\\Scripts\\python -m pip install --quiet -r requirements.txt
                    ''')
                }
            }
        }

        stage('Syntax check') {
            steps {
                script {
                    run('.venv/bin/python -m compileall -q rollback_tool main.py ci_notify.py',
                        '.venv\\Scripts\\python -m compileall -q rollback_tool main.py ci_notify.py')
                }
            }
        }

        stage('Unit tests') {
            steps {
                script {
                    run('.venv/bin/python -m pytest -v --junitxml=reports/junit.xml',
                        '.venv\\Scripts\\python -m pytest -v --junitxml=reports\\junit.xml')
                }
            }
        }
    }

    post {
        always {
            junit allowEmptyResults: true, testResults: 'reports/junit.xml'
            script {
                // A Webex problem must never hide the real build result.
                try {
                    withCredentials([
                        string(credentialsId: 'webex-token', variable: 'WEBEX_TOKEN'),
                        string(credentialsId: 'webex-room-id', variable: 'WEBEX_ROOM_ID')
                    ]) {
                        def status = currentBuild.currentResult
                        run(".venv/bin/python ci_notify.py ${status}",
                            ".venv\\Scripts\\python ci_notify.py ${status}")
                    }
                } catch (err) {
                    echo "Webex notification skipped: ${err}"
                }
            }
        }
    }
}
