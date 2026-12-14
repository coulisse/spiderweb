from flask_wtf import FlaskForm
from wtforms import BooleanField, StringField, PasswordField, SubmitField, SelectField
from wtforms.validators import DataRequired, Length, EqualTo, Regexp, ValidationError
from lib.password_policy import check_password

def password_strength(form, field):
    """Password policy (see lib/password_policy.py)."""
    username = getattr(getattr(form, 'username', None), 'data', None)
    if username is None:   # registration: the username is the callsign
        username = getattr(getattr(form, 'callsign', None), 'data', None)
    if username is None:
        username = getattr(form, 'current_username', None)
    reason = check_password(field.data, username)
    if reason:
        raise ValidationError(reason)


class LoginForm(FlaskForm):
    username = StringField('Username', validators=[DataRequired(), Length(min=3, max=20)])
    password = PasswordField('Password', validators=[DataRequired()])
    submit = SubmitField('Login')

class MfaCodeForm(FlaskForm):
    """The code of the authenticator app (or a recovery code) and, when it is needed, the password."""
    code = StringField('Code', validators=[DataRequired(), Length(max=20)])
    password = PasswordField('Password')
    submit = SubmitField('Continue')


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
    """Registration with a password chosen by the user: the callsign is the username."""
    callsign = StringField('Callsign', validators=[DataRequired(), Length(max=10)])
    password = PasswordField('Password', validators=[DataRequired(), password_strength])
    confirm_password = PasswordField('Confirm password',
                                     validators=[DataRequired(), EqualTo('password', message='Passwords must match.')])
    email = StringField('Email (optional)', validators=[Length(max=100)])
    website = StringField('Website')   # hidden trap for robots: a person leaves it empty
    submit = SubmitField('Register')


class CallsignForm(FlaskForm):
    """Callsign of who registers with an external provider (Google)."""
    callsign = StringField('Callsign', validators=[DataRequired(), Length(max=10)])
    website = StringField('Website')   # hidden trap for robots
    submit = SubmitField('Register')


class SetPasswordForm(FlaskForm):
    """Password of who has registered with Google and has none yet."""
    password = PasswordField('Password', validators=[DataRequired(), password_strength])
    confirm_password = PasswordField('Confirm password',
                                     validators=[DataRequired(), EqualTo('password', message='Passwords must match.')])
    submit = SubmitField('Set password')


class SpotForm(FlaskForm):
    """A spot to send to the cluster; the values are checked again by lib/spot_send.py."""
    dx_call = StringField('Callsign you heard', validators=[DataRequired(), Length(max=12)])
    frequency = StringField('Frequency (kHz)', validators=[DataRequired(), Length(max=9)])
    dx_password = PasswordField('Your password on the cluster', validators=[Length(max=100)])
    dx_forget = BooleanField('Forget the saved password')
    comment = StringField('Comment', validators=[Length(max=100)])   # only a guard: the limit is MAX_COMMENT, checked with the other fields in lib/spot_send.py
    submit = SubmitField('Send the spot')
