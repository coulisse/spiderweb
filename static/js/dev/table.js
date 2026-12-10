class table_builder {
	/**
	 * Table builder constructor
	 * @param selector {string} The html identifier where build the spots table 
	*/
	constructor(selector) {
		this.selector = selector;
		this.current_data = [];
		this.first_time = true;
	}
	/**
	 * @return last_rowid {integer} the last rowid 
	*/
	getLastRowId() {
		let last_rowid;
		if (this.current_data == null) {
			last_rowid = 0;
		} else {
			if (this.current_data.length < 1) {
				last_rowid = 0;
			} else {
				last_rowid = this.current_data[0].rowid;
			}
		}
		return last_rowid;
	}

	resetData() {
		this.current_data = [];
	}
	/**
	 * @param line {object}  with the data of a single spot
	 * @param isnew {boolean} is the new rows indicator
	 * @param dt_current {string} current date in dd/mm/yyyy format
	 * @param callsign {string} optional callsign 
	 * @return a &lt;tr&gt; dom element
	*/
	#buildRow(line, isnew, dt_current, callsign = '') {
		const row = document.createElement('tr');

		if (callsign.length > 0) {
			/* 
			do not check new lines 
			*/
		} else if (isnew && !this.first_time) {
			row.className = 'table-info';
		}

		//Column: DE search on QRZ
		const i_qrzde = document.createElement('i');
		i_qrzde.className = 'bi-search';
		i_qrzde.role = 'button';
		i_qrzde.ariaLabel = line.de;
		const a_qrzde = document.createElement('a');
		a_qrzde.href = qrz_url + line.de;
		a_qrzde.target = '_blank';
		a_qrzde.rel = 'noopener';
		const span_qrzde = document.createElement('span');

		//Mark DE if it found in callsign search
		if (line.de == callsign) {
			const mark_qrzde = document.createElement('mark');
			mark_qrzde.textContent = line.de;
			span_qrzde.appendChild(mark_qrzde);
		} else {
			span_qrzde.textContent = '\xa0' + line.de;
		}

		const td_qrzde = document.createElement('td');

		a_qrzde.appendChild(i_qrzde);
		td_qrzde.appendChild(a_qrzde);
		td_qrzde.appendChild(span_qrzde);
		row.append(td_qrzde);

		//Column: frequency
		var freq = Intl.NumberFormat('it-IT', {
			style: 'decimal'
		}).format(line.freq);

		const span_freq = document.createElement('span');
		span_freq.className = 'badge bg-warning text-dark badge-responsive';
		span_freq.textContent = freq;

		const td_freq = document.createElement('td');
		td_freq.appendChild(span_freq);

		//mode of the spot, a click on it sets the Mode filter (idea from the wifi75/spiderweb fork)
		if (line.mode) {
			row.dataset.mode = line.mode;
			const span_mode = document.createElement('span');
			span_mode.className = 'badge text-bg-secondary spot-mode ms-1';
			span_mode.role = 'button';
			span_mode.title = 'Filter by ' + line.mode;
			span_mode.textContent = line.mode;
			td_freq.appendChild(span_mode);
		}

		row.appendChild(td_freq);

		//Column: DX (with ADXO Management)
		var adxo = findAdxo(my_adxo_events, line.dx);
		var adxo_link = '<a href=' + adxo_url + ' target=_blank rel=noopener >NG3K Website</a>';
		const i_qrzdx = document.createElement('i');
		i_qrzdx.className = 'bi-search';
		i_qrzdx.role = 'button';
		i_qrzdx.ariaLabel = line.dx;
		const a_qrzdx = document.createElement('a');
		a_qrzdx.href = qrz_url + line.dx;
		a_qrzdx.target = '_blank';
		a_qrzdx.rel = 'noopener';
		const span_qrzdx = document.createElement('span');

		//Mark DX if it found in callsign search
		const mark_qrzdx = document.createElement('mark');
		mark_qrzdx.textContent = line.dx;
		if (line.dx == callsign) {
			span_qrzdx.appendChild(mark_qrzdx);
		} else {
			span_qrzdx.textContent = '\xa0' + line.dx;
		}

		if (adxo != undefined) {
			const i_adxo = document.createElement('i');
			i_adxo.tabIndex = 0;
			i_adxo.className = 'bi-megaphone-fill';
			i_adxo.style = 'color: cornflowerblue;';
			i_adxo.role = 'button';
			i_adxo.ariaLabel = 'dx_operations';
			i_adxo.setAttribute('data-bs-container', 'body');
			i_adxo.setAttribute('data-bs-toggle', 'popover');
			i_adxo.setAttribute('data-bs-trigger', 'focus');
			i_adxo.setAttribute('data-bs-sanitizer', 'true');
			i_adxo.setAttribute('data-bs-placement', 'auto');
			i_adxo.setAttribute('data-bs-html', 'true');
			i_adxo.setAttribute('data-bs-title', 'Announced DX Op.: ' + adxo.summary);
			i_adxo.setAttribute('data-bs-content', adxo.description + 'data from  ' + adxo_link);
			span_qrzdx.appendChild(i_adxo);
		}

		//Listen to the spot on a WebSDR (idea from the wifi75/spiderweb fork)
		if (typeof websdr_url === 'string' && websdr_url !== '') {
			const a_sdr = document.createElement('a');
			a_sdr.href = websdr_url.replace('{freq}', Math.round(line.freq * 10) / 10).replace('{mode}', websdr_mode(line));
			a_sdr.target = 'websdr';
			a_sdr.rel = 'noopener';
			a_sdr.title = 'Listen on WebSDR';
			a_sdr.ariaLabel = 'listen on websdr';
			const i_sdr = document.createElement('i');
			i_sdr.className = 'bi-headphones ms-1';
			a_sdr.appendChild(i_sdr);
			span_qrzdx.appendChild(a_sdr);
		}

		const td_qrzdx = document.createElement('td');
		a_qrzdx.appendChild(i_qrzdx);
		td_qrzdx.appendChild(a_qrzdx);
		td_qrzdx.append(span_qrzdx);
		row.appendChild(td_qrzdx);

		//Column: Flag
		try {
			const span_flag = document.createElement('span');
			span_flag.className = 'img-flag fi fi-' + line.iso;
			span_flag.setAttribute('data-bs-container', 'body');
			span_flag.setAttribute('data-bs-toggle', 'popover');
			span_flag.setAttribute('data-bs-trigger', 'hover');
			span_flag.setAttribute('data-bs-placement', 'left');
			span_flag.setAttribute('data-bs-content', line.country);

			const td_flag = document.createElement('td');
			td_flag.appendChild(span_flag);
			row.appendChild(td_flag);

		} catch (err) {
			console.log(err);
			console.log('error creating flag');
			const td_flag = document.createElement('td');
			row.appendChild(td_flag);
		}

		//Column: Country
		const td_country_code = document.createElement('td');
		td_country_code.className = 'd-none d-lg-table-cell d-xl-table-cell';
		td_country_code.textContent = line.country;
		row.appendChild(td_country_code);

		//Column: Comment			
		const td_comm = document.createElement('td');
		td_comm.className = 'd-none d-lg-table-cell d-xl-table-cell';
		try {
			td_comm.textContent = line.comm.substring(0, 100);
		} catch (err) {
			td_comm.textContent = '';
		}
		row.appendChild(td_comm);

		//Column: UTC			
		let dt = new Date(line.time * 1000);
		let hh = '00' + dt.getUTCHours();
		hh = hh.substring(hh.length - 2, hh.length);
		let mi = '00' + dt.getMinutes();
		mi = mi.substring(mi.length - 2, mi.length);
		let dd = '00' + dt.getUTCDate();
		dd = dd.substring(dd.length - 2, dd.length);
		let mo = '00' + (Number(dt.getUTCMonth()) + 1);
		mo = mo.substring(mo.length - 2, mo.length);
		let yy = dt.getUTCFullYear();
		let tm = hh + ':' + mi;
		dt = dd + '/' + mo + '/' + yy;

		const div_date_time = document.createElement('div');
		div_date_time.className = 'd-flex flex-column';
		const p_time = document.createElement('div');
		p_time.textContent = tm;
		div_date_time.appendChild(p_time);
		if (dt != dt_current) {
			const p_date = document.createElement('div');
			p_date.textContent = dt;
			div_date_time.appendChild(p_date);
		}

		//a div is not valid directly inside a row: it needs its own cell (fix seen in the wifi75/spiderweb fork)
		const td_date_time = document.createElement('td');
		td_date_time.appendChild(div_date_time);
		row.appendChild(td_date_time);

		//Finally append the row created to the table
		return row;
	}

	/**
	 * Build the table with the spot
	 *
	 * @param data {json} The payload with all the spots received from cluster
	 * @param rl {json} Row List
	 * @param callsign {string} An optional parameter with the callsign to search
	 */
	build(data, callsign) {

		if (data != null) {

			//get current date
			let d = new Date();
			let dd_current = '00' + d.getUTCDate();
			dd_current = dd_current.substring(dd_current.length - 2, dd_current.length);
			let mo_current = '00' + (Number(d.getUTCMonth()) + 1);
			mo_current = mo_current.substring(mo_current.length - 2, mo_current.length);
			let yy_current = d.getUTCFullYear();
			let dt_current = dd_current + '/' + mo_current + '/' + yy_current;

			//empty the table
			document.getElementById(this.selector).replaceChildren();

			//insert in table new elements
			let merge_data = [];
			for (let i = 0; i < data.length; i++) {
				document.getElementById(this.selector).append(this.#buildRow(data[i], true, dt_current, callsign));
				merge_data.push(data[i]);
			}

			//insert in html table previous elements
			for (let i = 0; i < this.current_data.length - data.length; i++) {
				document.getElementById(this.selector).append(this.#buildRow(this.current_data[i], false, dt_current, callsign));
				merge_data.push(this.current_data[i]);
			}

			//a beep for the new spots, but not on the first load or after a change of the filters
			if (callsign === undefined && !this.first_time && data.length > 0 && this.current_data.length > 0) {
				play_beep();
			}

			//replace current data with merge
			this.current_data = merge_data;

			var popoverTriggerList = [].slice.call(document.querySelectorAll('[data-bs-toggle="popover"]'));
			var popoverList = popoverTriggerList.map(function (popoverTriggerEl) {
				return new bootstrap.Popover(popoverTriggerEl);
			});

			this.first_time = false;
		}
	}
} //end class


/********************************************************************************
 * javascript used to popolate main  table with spots            
 * ******************************************************************************/
const adxo_url = 'https://www.ng3k.com/misc/adxo.html';
const qrz_url = 'https://www.qrz.com/db/';
const tb = new table_builder('bodyspot');
var params_sv = {};

/**
 * Decode Announced Dx Operation (ng3k)
 *
 * @param adxo {adxo} This is the json containing all the dxo events
 * @param callsign_to_find {callsign_to_find} The callsign of the current dx line
 */
function findAdxo(adxo, callsign_to_find) {
	if (adxo) {
		for (let i = 0; i < adxo.length; i++) {
			if (adxo[i].callsign == callsign_to_find) {
				return adxo[i];
			}
		}
	}
}


/* Filter settings are kept in a technical cookie */
const FILTER_COOKIE = 'spiderweb_filters';
const FILTER_LISTS = ['dxcalls', 'band', 'mode', 'de_re', 'dx_re', 'cqdeInput', 'cqdxInput'];
const FILTER_FLAGS = ['exclft8', 'exclft4', 'adxo'];
const FILTER_TEXTS = ['comm_inc', 'comm_exc'];

/**
 * Save the current filter settings
 */
function save_filters() {
	const filters = {};
	FILTER_LISTS.forEach(id => {
		filters[id] = [].map.call(document.getElementById(id).selectedOptions, option => option.value);
	});
	FILTER_FLAGS.forEach(id => {
		filters[id] = document.getElementById(id).checked;
	});
	FILTER_TEXTS.forEach(id => {
		filters[id] = document.getElementById(id).value;
	});
	setCookie(FILTER_COOKIE, encodeURIComponent(JSON.stringify(filters)), 365);
}

/**
 * Restore the saved filter settings. It must run before Tom Select is created
 */
function restore_filters() {
	let filters;
	try {
		filters = JSON.parse(getCookie(FILTER_COOKIE));
	} catch (err) {
		return; //nothing saved, or not readable
	}

	FILTER_LISTS.forEach(id => {
		const values = filters[id];
		if (!Array.isArray(values)) {
			return;
		}
		const select = document.getElementById(id);
		if (id === 'dxcalls') {  //callsigns typed by hand are not in the list
			const known = [].map.call(select.options, option => option.value);
			values.filter(value => !known.includes(value)).forEach(value => select.add(new Option(value, value)));
		}
		[].forEach.call(select.options, option => {
			option.selected = values.includes(option.value);
		});
	});
	FILTER_FLAGS.forEach(id => {
		document.getElementById(id).checked = filters[id] === true;
	});
	FILTER_TEXTS.forEach(id => {
		document.getElementById(id).value = typeof filters[id] === 'string' ? filters[id] : '';
	});
}

/**
 * Forget the saved filter settings, after the form has been reset
 */
function delete_filters() {
	//Tom Select would show again the restored callsigns
	document.getElementById('dxcalls').tomselect.clear(true);
	setCookie(FILTER_COOKIE, '', -1);
}

/**
 * The filters of the toolbar and of the panel are chips: buttons that show and change the
 * options of the (hidden) selects. When nothing is chosen in a group, every value is shown
 */
const CHIP_SELECTS = ['band', 'mode', 'de_re', 'dx_re'];
const FILTER_NAMES = { band: 'Band', mode: 'Mode', de_re: 'De', dx_re: 'Dx', cqdeInput: 'CQ De', cqdxInput: 'CQ Dx' };

function every_selected(select) {
	return [].every.call(select.options, option => option.selected);
}

function select_all(select) {
	[].forEach.call(select.options, option => { option.selected = true; });
}

/**
 * Create the chips, one for every option of the select they belong to
 */
function build_chips() {
	CHIP_SELECTS.forEach(id => {
		const select = document.getElementById(id);
		if (![].some.call(select.options, option => option.selected)) {
			select_all(select); //an old cookie with nothing selected
		}
	});
	document.querySelectorAll('.chips[data-for]').forEach(box => {
		const select = document.getElementById(box.dataset.for);
		[].forEach.call(select.options, option => {
			const chip = document.createElement('button');
			chip.type = 'button';
			chip.className = 'chip';
			chip.dataset.value = option.value;
			chip.textContent = option.textContent;
			chip.setAttribute('aria-pressed', 'false');
			box.appendChild(chip);
		});
		box.addEventListener('click', event => {
			const chip = event.target.closest('.chip');
			if (chip) {
				toggle_chip(select, chip.dataset.value);
			}
		});
	});
}

/**
 * A click on a chip: from "all" selects only that value, then adds or removes values.
 * Removing the last one goes back to "all"
 */
function toggle_chip(select, value) {
	const all = every_selected(select);
	[].forEach.call(select.options, option => {
		if (all) {
			option.selected = option.value === value;
		} else if (option.value === value) {
			option.selected = !option.selected;
		}
	});
	if (![].some.call(select.options, option => option.selected)) {
		select_all(select);
	}
	filters_changed();
}

function sync_chips() {
	document.querySelectorAll('.chips[data-for]').forEach(box => {
		const select = document.getElementById(box.dataset.for);
		const all = every_selected(select);
		[].forEach.call(box.children, chip => {
			const option = [].find.call(select.options, o => o.value === chip.dataset.value);
			chip.setAttribute('aria-pressed', !all && option.selected);
		});
	});
}

/**
 * The filters that are not "show everything": a label and how to remove each of them
 */
function active_filters() {
	const list = [];
	CHIP_SELECTS.forEach(id => {
		const select = document.getElementById(id);
		if (!every_selected(select)) {
			[].filter.call(select.options, option => option.selected).forEach(option => {
				list.push({
					id, panel: id.endsWith('_re'), label: FILTER_NAMES[id] + ' ' + option.textContent,
					remove: () => toggle_chip(select, option.value)
				});
			});
		}
	});
	[['exclft8', 'Hide FT8'], ['exclft4', 'Hide FT4'], ['adxo', 'Announced DX']].forEach(([id, label]) => {
		const box = document.getElementById(id);
		if (box.checked) {
			list.push({ id, panel: true, label, remove: () => { box.checked = false; filters_changed(); } });
		}
	});
	[['comm_inc', 'Comment: '], ['comm_exc', 'Not: ']].forEach(([id, prefix]) => {
		const input = document.getElementById(id);
		const text = input.value.trim();
		if (text !== '') {
			const shown = text.length > 24 ? text.slice(0, 24) + '…' : text;
			list.push({ id, panel: true, label: prefix + shown, remove: () => { input.value = ''; filters_changed(); } });
		}
	});
	['cqdeInput', 'cqdxInput'].forEach(id => {
		const select = document.getElementById(id);
		if (select.value !== '') {
			list.push({
				id, panel: true, label: FILTER_NAMES[id] + ' ' + select.value,
				remove: () => { select.value = ''; filters_changed(); }
			});
		}
	});
	return list;
}

/**
 * Show the active filters under the toolbar, and how many of them are in the panel
 */
function render_active() {
	const list = active_filters();
	const box = document.getElementById('active-chips');
	box.replaceChildren();
	list.forEach(item => {
		const chip = document.createElement('button');
		chip.type = 'button';
		chip.className = 'chip chip-active chip-removable';
		chip.title = 'Remove ' + item.label;
		chip.append(item.label + ' ');
		const icon = document.createElement('i');
		icon.className = 'bi-x-lg';
		icon.setAttribute('aria-hidden', 'true');
		chip.appendChild(icon);
		chip.addEventListener('click', item.remove);
		box.appendChild(chip);
	});
	document.getElementById('filters-active').classList.toggle('d-none', list.length === 0);
	const in_panel = list.filter(item => item.panel).length;
	const count = document.getElementById('filters-count');
	count.textContent = in_panel;
	count.classList.toggle('d-none', in_panel === 0);
}

/**
 * A filter has been changed: update the view, remember the settings and look for the spots
 */
function filters_changed() {
	sync_chips();
	render_active();
	save_filters();
	refresh_timer();
}

/**
 * Reception mode to tune a WebSDR: cw, or sideband (below 10 MHz lower, above upper)
 */
function websdr_mode(line) {
	if (line.mode === 'CW') {
		return 'cw';
	}
	return line.freq < 10000 ? 'lsb' : 'usb';
}

/**
 * Mode filter of the side panel to use for the mode written in a spot.
 * The modes without their own frequencies (FM, RTTY...) belong to the group of their band plan
 */
const MODE_TO_FILTER = { CW: 'cw', SSB: 'phone', FM: 'phone', FT8: 'digi-ft8', FT4: 'digi-ft4' };

/**
 * A click on the mode of a spot selects only that mode in the Mode filter of the side panel,
 * a second click on the same mode selects all the modes again
 *
 * @param mode {string} the mode written in the spot, ie. FT8
 */
function filter_by_mode(mode) {
	const select = document.getElementById('mode');
	const wanted = MODE_TO_FILTER[mode] || 'digi';
	const selected = [].filter.call(select.options, option => option.selected).map(option => option.value);
	const only_this = selected.length === 1 && selected[0] === wanted;
	[].forEach.call(select.options, option => {
		option.selected = only_this || option.value === wanted;
	});
	filters_changed();
}

/**
 * Function to filter spot when pressed the search button on filter
 * This function trigger the search, also triggered by timer
 */
function mySearch(event) {
	event.preventDefault();
	refresh_timer(); //force the call of query 
}

/**
 * Function for construct query string for single value selection
 *
 * @param id {string} The html identifier used for filter
 * @param len {number} The maximum number of element that could be selected; use -1 if the filter permits a single selection
 * @param qry_json {object} The input json 
 */
function compose_filter(id, len, qry_json) {

	try {
		if (len == 0) {  //checkboxes
			qry_json[id] = document.getElementById(id).checked; 
		} else {
			let selectedFilter = [].map.call(document.getElementById(id).selectedOptions, option => option.value);
			if (selectedFilter.length < len) { //lists
				qry_json[id] = [];
				selectedFilter.map(function (el) {
					if (el) {
						qry_json[id].push(el);
					} else {
						return '';
					}
				});
			} else if (len == -1) {    //combo-box
				selectedFilter.map(function (el) {
					if (el) {
						qry_json[id] = el;
					} else {
						return '';
					}
				});
			}
		}
	}
	catch (err) {
		if (err instanceof TypeError) {
			console.log(err.name + ' managed - it is ok: probabilly ther is no filter on cq region');
		} else {
			throw err;
		}
	}

	return qry_json;
}

/**
 * Search / Filter cluster spot based on filter settings            
 * Gets the filter values, constructs the query parameter and 
 * make the request to the server
 */
function refresh_timer() {

	let params = {};

	//get other filters
	params = compose_filter('dxcalls', 14, params);
	params = compose_filter('band', 14, params);
	params = compose_filter('de_re', 7, params);
	params = compose_filter('dx_re', 7, params);
	params = compose_filter('mode', document.getElementById('mode').options.length, params);
	params = compose_filter('cqdeInput', -1, params);
	params = compose_filter('cqdxInput', -1, params);
	params = compose_filter('exclft8', 0, params);
	params = compose_filter('exclft4', 0, params);
	params = compose_filter('adxo', 0, params);
	FILTER_TEXTS.forEach(id => {
		const text = document.getElementById(id).value.trim();
		if (text !== '') {
			params[id] = text;
		}
	});


	delete params_sv['lr'];  //remove line row number, for future param comparison	
	//If the filter is changed we need to reset the data table and restart from rowid=0
	if (JSON.stringify(params) !== JSON.stringify(params_sv)) {
		tb.resetData();
		params_sv = params;
	}
	params['lr'] = tb.getLastRowId();

	//Open a new connection, using the GET request on the URL endpoint
	//let csrfToken = document.querySelector("meta[name='csrf-token']").getAttribute("content");	
	fetch('spotlist', {
		method: 'POST',
		cache: 'no-cache',
		credentials: 'same-origin',
		headers: {
			'Content-Type': 'application/json'
		},
		body: JSON.stringify(params)
	})
		.then((response) => response.json())
		.then((data_new) => {
			try {
				tb.build(data_new);
			} catch (err) {
				console.log(err);
				console.log(err.stack);
				console.log(data_new);
			}
		});
}




/********************************************************************************
 * Beep for the new spots: it is off until the user turns it on
 * (idea from the wifi75/spiderweb and 9M2PJU/spiderweb forks)
 * ******************************************************************************/
const SOUND_COOKIE = 'spiderweb_sound';
let audio_ctx = null;
let last_beep = 0;

function sound_enabled() {
	return getCookie(SOUND_COOKIE) === 'on';
}

function get_audio() {
	const AudioCtx = window.AudioContext || window.webkitAudioContext;
	if (!AudioCtx) {
		return null;
	}
	if (audio_ctx === null) {
		audio_ctx = new AudioCtx();
	}
	if (audio_ctx.state === 'suspended') {
		audio_ctx.resume();
	}
	return audio_ctx;
}

/**
 * Two short notes, generated here: no audio file is needed.
 * At most one beep every 2 seconds
 */
function play_beep(force = false) {
	const now = Date.now();
	if (!force && (!sound_enabled() || now - last_beep < 2000)) {
		return;
	}
	const ctx = get_audio();
	if (ctx === null || ctx.state !== 'running') {
		return;
	}
	last_beep = now;
	[[880, 0], [1320, 0.09]].forEach(([hz, delay]) => {
		const osc = ctx.createOscillator();
		const gain = ctx.createGain();
		const t0 = ctx.currentTime + delay;
		osc.type = 'sine';
		osc.frequency.value = hz;
		gain.gain.setValueAtTime(0.0001, t0);
		gain.gain.exponentialRampToValueAtTime(0.05, t0 + 0.01);
		gain.gain.exponentialRampToValueAtTime(0.0001, t0 + 0.16);
		osc.connect(gain);
		gain.connect(ctx.destination);
		osc.start(t0);
		osc.stop(t0 + 0.18);
	});
}

function show_sound_state() {
	const on = sound_enabled();
	const button = document.getElementById('btn-sound');
	button.setAttribute('aria-pressed', on);
	button.title = on ? 'Sound for new spots: on' : 'Sound for new spots: off';
	button.firstElementChild.className = (on ? 'bi-volume-up-fill' : 'bi-volume-mute-fill') + ' fs-5';
	button.classList.toggle('text-white', on);
	button.classList.toggle('text-white-50', !on);
}

/**
 * Turn the sound on or off. The click is also the user action that the browser needs to play audio
 */
function toggle_sound() {
	setCookie(SOUND_COOKIE, sound_enabled() ? '' : 'on', sound_enabled() ? -1 : 365);
	show_sound_state();
	if (sound_enabled()) {
		play_beep(true);
	}
}
