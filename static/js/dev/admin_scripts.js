document.addEventListener('DOMContentLoaded', function() {
    // Select all forms with the class 'delete-user-form'
    const deleteForms = document.querySelectorAll('.delete-user-form');

    deleteForms.forEach(form => {
        form.addEventListener('submit', function(event) {
            const username = this.action.split('/').pop(); // Extracts username from the form's action URL
            const confirmation = confirm(`Are you sure you want to delete ${username}?`);

            if (!confirmation) {
                event.preventDefault(); // Prevent the form from submitting if the user clicks "Cancel"
            }
        });
    });
});

// Configuration form: the rows of the menu (add, remove, move) and their names before the form is sent
document.addEventListener('DOMContentLoaded', function() {
    const form = document.getElementById('config-form');
    const container = document.getElementById('menu-rows');
    const template = document.getElementById('menu-row-template');
    if (!form || !container || !template) {
        return;
    }
    const max = parseInt(container.dataset.max, 10) || 30;
    const rows = () => Array.from(container.querySelectorAll('[data-menu-row]'));

    // the name of every field says the position of its row: menu-<position>-<field>
    function renumber() {
        rows().forEach((row, position) => {
            row.querySelectorAll('[name], [id], label[for]').forEach(element => {
                ['name', 'id', 'for'].forEach(attribute => {
                    const value = element.getAttribute(attribute);
                    if (value) {
                        element.setAttribute(attribute, value.replace(/^(menu-(?:ext-)?)(?:\d+|__N__)/, '$1' + position));
                    }
                });
            });
        });
        const add = form.querySelector('[data-menu-action="add"]');
        if (add) {
            add.disabled = rows().length >= max;
        }
    }

    form.addEventListener('click', function(event) {
        const button = event.target.closest('[data-menu-action]');
        if (!button) {
            return;
        }
        const action = button.dataset.menuAction;
        const row = button.closest('[data-menu-row]');
        if (action === 'add' && rows().length < max) {
            container.appendChild(template.content.cloneNode(true));
        } else if (action === 'remove' && row) {
            row.remove();
        } else if (action === 'up' && row && row.previousElementSibling) {
            container.insertBefore(row, row.previousElementSibling);
        } else if (action === 'down' && row && row.nextElementSibling) {
            container.insertBefore(row.nextElementSibling, row);
        }
        renumber();
    });
    form.addEventListener('submit', renumber);
    renumber();
});

// after a form with errors the page opens on the first wrong field
document.addEventListener('DOMContentLoaded', function() {
    const wrong = document.querySelector('#config-form .is-invalid');
    if (wrong) {
        wrong.scrollIntoView({block: 'center'});
    }
});
