pipeline {
    agent any

    environment {
        DOCKERHUB_USER = 'kershteinguy'          // <-- change me
        IMAGE_NAME     = "${DOCKERHUB_USER}/hello-world"
        IMAGE_TAG      = "v${BUILD_NUMBER}"
        DOCKERHUB_CREDS = credentials('dockerhub-creds') // Jenkins "Username with password" credential
    }

    options {
        timestamps()
        disableConcurrentBuilds()
    }

    stages {
        stage('Clone Repository') {
            steps {
                checkout scm
            }
        }

        stage('Docker Build') {
            steps {
                sh 'docker build -t ${IMAGE_NAME}:build .'
            }
        }

        stage('Tag Image') {
            steps {
                sh '''
                    docker tag ${IMAGE_NAME}:build ${IMAGE_NAME}:${IMAGE_TAG}
                    docker tag ${IMAGE_NAME}:build ${IMAGE_NAME}:latest
                '''
            }
        }

        stage('Trivy Scan') {
            steps {
                // Fail the build on HIGH/CRITICAL vulnerabilities that have a fix available
                sh '''
                    trivy image --exit-code 1 --severity HIGH,CRITICAL \
                        --ignore-unfixed --no-progress ${IMAGE_NAME}:${IMAGE_TAG}
                '''
            }
        }

        stage('Push to Docker Hub') {
            steps {
                sh '''
                    echo "$DOCKERHUB_CREDS_PSW" | docker login -u "$DOCKERHUB_CREDS_USR" --password-stdin
                    docker push ${IMAGE_NAME}:${IMAGE_TAG}
                    docker push ${IMAGE_NAME}:latest
                '''
            }
        }
    }

    post {
        always {
            sh 'docker logout || true'
        }
        success {
            echo "Pushed ${IMAGE_NAME}:${IMAGE_TAG}"
        }
    }
}
