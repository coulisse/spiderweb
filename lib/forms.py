from flask_wtf import FlaskForm
from wtforms import StringField, PasswordField, SubmitField, SelectField
from wtforms.validators import DataRequired, Length, EqualTo, Regexp, ValidationError
from lib.password_policy import check_password

def password_strength(form, field):
    """Password policy (see lib/password_policy.py)."""
    username = getattr(getattr(form, 'username', None), 'data', None)
    if username is None:
        username = getattr(form, 'current_username', None)
    reason = check_password(field.data, username)
    if reason:
        raise ValidationError(reason)


class LoginForm(FlaskForm):
    username = StringField('Username', validators=[DataRequired(), Length(min=3, max=20)])
    password = PasswordField('Password', validators=[DataRequired()])
    submit = SubmitField('Login')

class ChangePasswordForm(FlaskForm):
    old_password = PasswordField('Old Password', validators=[DataRequired()])
    new_password = PasswordField('New Password', 
                                 validators=[DataRequired(), password_strength]) # Apply the custom validator
    confirm_password = PasswordField('Confirm New Password', 
                                     validators=[DataRequired(), EqualTo('new_password', message='Passwords must match.')])
    submit = SubmitField('Change Password')

class UserForm(FlaskForm):
    username = StringField('Username', validators=[DataRequired(), Length(min=3, max=20),
                                                   Regexp(r'^[A-Za-z0-9_.-]+$', message='Only letters, numbers, dot, dash and underscore.')])
    # Apply the custom validator here for new user creation
    password = PasswordField('Password', validators=[DataRequired(), password_strength]) 
    profile = SelectField('Profile', choices=[('user', 'Standard User'), ('admin', 'Administrator')], validators=[DataRequired()])
    submit = SubmitField('Save User')


class RegisterForm(FlaskForm):
    callsign = StringField('Callsign', validators=[DataRequired(), Length(max=10)])
    email = StringField('Email', validators=[DataRequired(), Length(max=100)])
    website = StringField('Website')   # hidden trap for robots: a person leaves it empty
    submit = SubmitField('Send the request')
