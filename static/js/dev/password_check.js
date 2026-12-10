/*
 * Shows, while a password is typed, what is asked of it and if it is acceptable.
 * The rules come from the server (script#password-policy) and are the same of lib/password_policy.py:
 * the server checks the password again, this is only a help for who types.
 *
 * Fields: <input data-password-check>            list of the rules under the field
 *         <input data-password-check="compact">  only one line (tables)
 *         data-username="x" or data-username-input="#id": the username, that must not be in the password
 *         <input data-password-confirm="#id">    tells if it is the same of the field #id
 */
'use strict';

/** True for runs like 123456789012345 or abcdefghijklmnop */
function isSequence(text) {
	const chars = Array.from(text);
	if (chars.length < 2) {
		return true;
	}
	const steps = new Set();
	const digits = /^[0-9]+$/.test(text);
	for (let i = 0; i + 1 < chars.length; i++) {
		steps.add(digits ? (Number(chars[i + 1]) - Number(chars[i]) + 10) % 10 : chars[i + 1].codePointAt(0) - chars[i].codePointAt(0));
	}
	const only = (value) => [...steps].every((step) => step === value);
	return only(1) || (digits ? only(9) : only(-1));
}

/**
 * The rules, with their state: 'ok', 'bad' or 'wait' (not evaluated yet).
 *
 * @param password {string} the password
 * @param username {string} the username that the password must not contain
 * @param policy {object} min, max and common (a Set) from the server
 */
function checkPassword(password, username, policy) {
	const length = Array.from(password).length;
	const low = password.toLowerCase();
	const letters = Array.from(low).filter((c) => /\p{L}/u.test(c)).join('');
	const typed = length > 0;
	const long_enough = length >= policy.min;
	const state = (ok, evaluated) => (!typed || !evaluated ? 'wait' : ok ? 'ok' : 'bad');
	const rules = [
		{ id: 'length', text: `At least ${policy.min} characters`, detail: typed ? `${length}/${policy.min}` : '', state: state(long_enough, true) },
		{ id: 'common', text: 'Not a common password', state: state(!(policy.common.has(low) || policy.common.has(letters)), long_enough) },
		{ id: 'predictable', text: 'Not repeated or consecutive characters', state: state(!(new Set(Array.from(low)).size < 5 || isSequence(low)), long_enough) }
	];
	if (username && username.length >= 4) {
		rules.push({ id: 'username', text: 'Does not contain the username', state: state(!low.includes(username.toLowerCase()), true) });
	}
	if (length > policy.max) {
		rules.push({ id: 'max', text: `At most ${policy.max} characters`, state: 'bad' });
	}
	return rules;
}

const RULE_ICONS = { ok: 'bi-check-circle-fill', bad: 'bi-x-circle-fill', wait: 'bi-circle' };

function ruleItem(rule) {
	const item = document.createElement('li');
	item.className = 'password-rule password-rule-' + rule.state;
	const icon = document.createElement('i');
	icon.className = RULE_ICONS[rule.state];
	icon.setAttribute('aria-hidden', 'true');
	item.append(icon, ' ', rule.text);
	if (rule.detail) {
		const detail = document.createElement('span');
		detail.className = 'password-rule-detail';
		detail.textContent = ' (' + rule.detail + ')';
		item.append(detail);
	}
	// the state is also a text, not only a color or an icon
	const label = document.createElement('span');
	label.className = 'visually-hidden';
	label.textContent = rule.state === 'ok' ? ': satisfied' : rule.state === 'bad' ? ': not satisfied' : '';
	item.append(label);
	return item;
}

function showRules(input, box, rules, compact) {
	const typed = input.value !== '';
	const failed = rules.filter((rule) => rule.state === 'bad');
	const acceptable = typed && failed.length === 0 && rules.every((rule) => rule.state === 'ok');
	input.classList.toggle('is-valid', acceptable);
	input.classList.toggle('is-invalid', typed && !acceptable && failed.length > 0);
	if (compact) {
		// the first problem, or the confirmation
		const shown = !typed ? rules[0] : acceptable ? { state: 'ok', text: 'The password meets the requirements' } : failed[0];
		box.replaceChildren(ruleItem(shown));
		return;
	}
	const summary = document.createElement('li');
	summary.className = 'password-summary ' + (acceptable ? 'password-rule-ok' : 'password-rule-wait');
	summary.textContent = !typed ? '' : acceptable ? 'The password meets the requirements' : 'The password does not meet the requirements yet';
	box.replaceChildren(...rules.map(ruleItem), ...(typed ? [summary] : []));
}

function attachCheck(input, policy) {
	const compact = input.dataset.passwordCheck === 'compact';
	const box = document.createElement(compact ? 'div' : 'ul');
	box.className = 'password-rules' + (compact ? ' password-rules-compact' : '');
	box.setAttribute('aria-live', 'polite');
	box.id = (input.id || 'password-' + Math.random().toString(36).slice(2)) + '-rules';
	(input.closest('.input-group') || input).insertAdjacentElement('afterend', box);
	input.setAttribute('aria-describedby', box.id);
	const usernameInput = input.dataset.usernameInput ? document.querySelector(input.dataset.usernameInput) : null;
	const update = () => {
		const username = usernameInput ? usernameInput.value.trim() : input.dataset.username || '';
		showRules(input, box, checkPassword(input.value, username, policy), compact);
	};
	input.addEventListener('input', update);
	if (usernameInput) {
		usernameInput.addEventListener('input', update);
	}
	update();
}

function attachConfirm(input) {
	const first = document.querySelector(input.dataset.passwordConfirm);
	if (!first) {
		return;
	}
	const box = document.createElement('div');
	box.className = 'password-rules password-rules-compact';
	box.setAttribute('aria-live', 'polite');
	input.insertAdjacentElement('afterend', box);
	const update = () => {
		const typed = input.value !== '';
		const same = input.value === first.value;
		input.classList.toggle('is-valid', typed && same);
		input.classList.toggle('is-invalid', typed && !same);
		box.replaceChildren(typed ? ruleItem({ state: same ? 'ok' : 'bad', text: same ? 'The two passwords are the same' : 'The two passwords are different' }) : '');
	};
	input.addEventListener('input', update);
	first.addEventListener('input', update);
}

function initPasswordCheck() {
	const source = document.getElementById('password-policy');
	if (!source) {
		return;
	}
	const policy = JSON.parse(source.textContent);
	policy.common = new Set(policy.common);
	document.querySelectorAll('input[data-password-check]').forEach((input) => attachCheck(input, policy));
	document.querySelectorAll('input[data-password-confirm]').forEach(attachConfirm);
}

if (typeof document !== 'undefined') {
	document.addEventListener('DOMContentLoaded', initPasswordCheck);
}
if (typeof module !== 'undefined') {
	module.exports = { checkPassword };  // for the tests
}
