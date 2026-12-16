
# Online Job Application Portal

## Project Description

The Online Job Application Portal is a web-based application developed using Python Flask and MySQL. It allows job seekers to explore job opportunities, apply for jobs, upload resumes and track their application status.

Administrators can manage job postings, users and applications through a separate admin dashboard.

## Technologies Used

- Python Flask
- MySQL
- HTML
- CSS
- JavaScript
- Git and GitHub
- Docker

## Main Features

### User Module
- User registration and login
- User dashboard
- Search jobs by title and company
- Search jobs by location
- Save and remove bookmarked jobs
- Upload PDF resumes
- View application status
- Receive application notifications
- View shortlisted and selected candidate instructions
- Manage user profile
- Job skill match score
- Download application report

### Admin Module
- Separate admin login
- Admin dashboard
- Add, edit and delete jobs
- Manage registered users
- View job applications
- View uploaded resumes
- Update application status
- Provide interview and next-step instructions
- View application analytics

## Database

MySQL is used to store:
- User details
- Job information
- Job applications
- Application statuses
- Saved jobs
- User profile information

## Project Structure

    online-job-application-portal/
    |
    |-- app.py
    |-- database.py
    |-- requirements.txt
    |-- docker-compose.yml
    |-- Dockerfile
    |-- README.md
    |-- .gitignore
    |
    |-- static/
    |   |-- css/
    |   |-- js/
    |
    |-- templates/
    |
    |-- uploads/

## Installation and Execution

1. Clone the GitHub repository.
2. Create and activate a Python virtual environment.
3. Install dependencies using:

       pip install -r requirements.txt

4. Create a MySQL database named jobportal.
5. Configure database credentials in a local .env file.
6. Run the application:

       python app.py

7. Open the application in your browser:

       http://127.0.0.1:5000

## Database Environment Variables

Configure these variables in your local .env file:

    DB_HOST=localhost
    DB_PORT=3306
    DB_USER=root
    DB_PASSWORD=your_mysql_password
    DB_NAME=jobportal

Never upload your actual .env file or database password to GitHub.

## DevOps Implementation

The project uses Git and GitHub for version control.

Docker configuration and containerization will be tested as part of the deployment process.

GitHub Actions will be used for continuous integration and automated testing.

## Project Objective

The objective of this project is to develop a practical online job application platform while demonstrating software development and core DevOps practices.
