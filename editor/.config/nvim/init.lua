-- always set leader first!
vim.keymap.set("n", "<Space>", "<Nop>", { silent = true })
vim.g.mapleader = "\\"

-- nvim-tree wants netrw gone, and it has to happen here rather than in the plugin
-- block: netrw loads during startup, well before lazy gets to it.
vim.g.loaded_netrw = 1
vim.g.loaded_netrwPlugin = 1

-------------------------------------------------------------------------------
--
-- preferences
--
-------------------------------------------------------------------------------
-- never ever folding
vim.opt.foldenable = false
vim.opt.foldmethod = 'manual'
vim.opt.foldlevelstart = 99
-- very basic "continue indent" mode (autoindent) is always on in neovim
-- could try smartindent/cindent, but meh.
-- vim.opt.cindent = true
-- XXX
-- vim.opt.cmdheight = 2
-- vim.opt.completeopt = 'menuone,noinsert,noselect'
-- not setting updatedtime because I use K to manually trigger hover effects
-- and lowering it also changes how frequently files are written to swap.
-- vim.opt.updatetime = 300
-- if key combos seem to be "lagging"
-- http://stackoverflow.com/questions/2158516/delay-before-o-opens-a-new-line
-- vim.opt.timeoutlen = 300
-- keep more context on screen while scrolling
vim.opt.scrolloff = 2
-- never show me line breaks if they're not there
vim.opt.wrap = true
-- always draw sign column. prevents buffer moving when adding/deleting sign
vim.opt.signcolumn = 'yes'
-- sweet sweet relative line numbers
vim.opt.relativenumber = true
-- and show the absolute line number for the current line
vim.opt.number = true
-- keep current content top + left when splitting
vim.opt.splitright = true
vim.opt.splitbelow = true
-- infinite undo!
-- NOTE: ends up in ~/.local/state/nvim/undo/
vim.opt.undofile = true
-- no swap files, ever
vim.opt.swapfile = false
--" Decent wildmenu
-- in completion, when there is more than one match,
-- list all matches, and only complete to longest common match
vim.opt.wildmode = 'list:longest'
-- when opening a file with a command (like :e),
-- don't suggest files like there:
vim.opt.wildignore = '.hg,.svn,*~,*.png,*.jpg,*.gif,*.min.js,*.swp,*.o,vendor,dist,_site'
-- tabs: go big or go home
vim.opt.shiftwidth = 4
vim.opt.softtabstop = 4
vim.opt.tabstop = 4
vim.opt.expandtab = true
-- case-insensitive search/replace
vim.opt.ignorecase = true
-- unless uppercase in search term
vim.opt.smartcase = true
-- never ever make my terminal beep
vim.opt.vb = true
-- more useful diffs (nvim -d)
--- by ignoring whitespace
vim.opt.diffopt:append('iwhite')
--- and using a smarter algorithm
--- https://vimways.org/2018/the-power-of-diff/
--- https://stackoverflow.com/questions/32365271/whats-the-difference-between-git-diff-patience-and-git-diff-histogram
--- https://luppeng.wordpress.com/2020/10/10/when-to-use-each-of-the-git-diff-algorithms/
vim.opt.diffopt:append('algorithm:histogram')
vim.opt.diffopt:append('indent-heuristic')
-- show a column at 80 characters as a guide for long lines
vim.opt.colorcolumn = '80'
--- except in Rust where the rule is 100 characters
vim.api.nvim_create_autocmd('Filetype', { pattern = 'zig', command = 'set colorcolumn=100' })
-- show more hidden characters
-- also, show tabs nicer
vim.opt.listchars = 'tab:^ ,nbsp:¬,extends:»,precedes:«,trail:•'
vim.opt.guicursor = "n-v-i-c:block-Cursor"

-------------------------------------------------------------------------------
--
-- hotkeys
--
-------------------------------------------------------------------------------
-- quick-open
vim.keymap.set('', '<C-p>', '<cmd>Files<cr>')
-- search buffers
vim.keymap.set('n', '<leader>;', '<cmd>Buffers<cr>')
-- quick-save
vim.keymap.set('n', '<leader>w', '<cmd>w<cr>')
-- make missing : less annoying
vim.keymap.set('n', ';', ':')
-- don't want press 3 keys to switch
vim.keymap.set('', '<C-j>', '<C-w><C-j>')
vim.keymap.set('', '<C-k>', '<C-w><C-k>')
-- Ctrl+j and Ctrl+k as Esc
-- vim.keymap.set('n', '<C-j>', '<Esc>')
-- vim.keymap.set('i', '<C-j>', '<Esc>')
-- vim.keymap.set('v', '<C-j>', '<Esc>')
-- vim.keymap.set('s', '<C-j>', '<Esc>')
-- vim.keymap.set('x', '<C-j>', '<Esc>')
-- vim.keymap.set('c', '<C-j>', '<Esc>')
-- vim.keymap.set('o', '<C-j>', '<Esc>')
-- vim.keymap.set('l', '<C-j>', '<Esc>')
-- vim.keymap.set('t', '<C-j>', '<Esc>')
-- Ctrl-j is a little awkward unfortunately:
-- https://github.com/neovim/neovim/issues/5916
-- So we also map Ctrl+k
-- vim.keymap.set('n', '<C-k>', '<Esc>')
-- vim.keymap.set('i', '<C-k>', '<Esc>')
-- vim.keymap.set('v', '<C-k>', '<Esc>')
-- vim.keymap.set('s', '<C-k>', '<Esc>')
-- vim.keymap.set('x', '<C-k>', '<Esc>')
-- vim.keymap.set('c', '<C-k>', '<Esc>')
-- vim.keymap.set('o', '<C-k>', '<Esc>')
-- vim.keymap.set('l', '<C-k>', '<Esc>')
-- vim.keymap.set('t', '<C-k>', '<Esc>')
-- Ctrl+h to stop searching
vim.keymap.set('v', '<C-h>', '<cmd>nohlsearch<cr>')
vim.keymap.set('n', '<C-h>', '<cmd>nohlsearch<cr>')
-- Jump to start and end of line using the home row keys
vim.keymap.set('', 'H', '^')
vim.keymap.set('', 'L', '$')
-- Neat X clipboard integration
-- <leader>p will paste clipboard into buffer
-- <leader>c will copy entire buffer into clipboard
vim.keymap.set('n', '<leader>p', '<cmd>read !xclip -sel c<cr>')
vim.keymap.set('n', '<leader>c', '<cmd>w !xclip -sel c<cr><cr>')
-- over ssh, send yanks back to the local terminal's clipboard with OSC 52.
-- nvim can't detect OSC 52 support through tmux, so it has to be explicit.
if vim.env.SSH_CONNECTION then
  local copy = require('vim.ui.clipboard.osc52').copy('+')
  vim.api.nvim_create_autocmd('TextYankPost', {
    callback = function()
      if vim.v.event.operator == 'y' then
        copy(vim.v.event.regcontents)
      end
    end,
  })
end
-- <leader><leader> toggles between buffers
vim.keymap.set('n', '<leader><leader>', '<c-^>')
-- <leader>, shows/hides hidden characters
vim.keymap.set('n', '<leader>,', ':set invlist<cr>')
-- always center search results
vim.keymap.set('n', 'n', 'nzz', { silent = true })
vim.keymap.set('n', 'N', 'Nzz', { silent = true })
vim.keymap.set('n', '*', '*zz', { silent = true })
vim.keymap.set('n', '#', '#zz', { silent = true })
vim.keymap.set('n', 'g*', 'g*zz', { silent = true })
-- "very magic" (less escaping needed) regexes by default
vim.keymap.set('n', '?', '?\\v')
vim.keymap.set('n', '/', '/\\v')
vim.keymap.set('c', '%s/', '%sm/')
-- open new file adjacent to current file
vim.keymap.set('n', '<leader>o', ':e <C-R>=expand("%:p:h") . "/" <cr>')
-- no arrow keys --- force yourself to use the home row
vim.keymap.set('n', '<up>', '<nop>')
vim.keymap.set('n', '<down>', '<nop>')
vim.keymap.set('i', '<up>', '<nop>')
vim.keymap.set('i', '<down>', '<nop>')
vim.keymap.set('i', '<left>', '<nop>')
vim.keymap.set('i', '<right>', '<nop>')
-- let the left and right arrows be useful: they can switch buffers
vim.keymap.set('n', '<left>', ':bp<cr>')
vim.keymap.set('n', '<right>', ':bn<cr>')
-- make j and k move by visual line, not actual line, when text is soft-wrapped
vim.keymap.set('n', 'j', 'gj')
vim.keymap.set('n', 'k', 'gk')
-- handy keymap for replacing up to next _ (like in variable names)
vim.keymap.set('n', '<leader>m', 'ct_')
-- F1 is pretty close to Esc, so you probably meant Esc
vim.keymap.set('', '<F1>', '<Esc>')
vim.keymap.set('i', '<F1>', '<Esc>')

-------------------------------------------------------------------------------
--
-- autocommands
--
-------------------------------------------------------------------------------
-- highlight yanked text
vim.api.nvim_create_autocmd(
    'TextYankPost',
    {
        pattern = '*',
        command = 'silent! lua vim.highlight.on_yank({ timeout = 500 })'
    }
)
-- jump to last edit position on opening file
vim.api.nvim_create_autocmd(
    'BufReadPost',
    {
        pattern = '*',
        callback = function(ev)
            if vim.fn.line("'\"") > 1 and vim.fn.line("'\"") <= vim.fn.line("$") then
                -- except for in git commit messages
                -- https://stackoverflow.com/questions/31449496/vim-ignore-specifc-file-in-autocommand
                if not vim.fn.expand('%:p'):find('.git', 1, true) then
                    vim.cmd('exe "normal! g\'\\""')
                end
            end
        end
    }
)
-- prevent accidental writes to buffers that shouldn't be edited
vim.api.nvim_create_autocmd('BufRead', { pattern = '*.orig', command = 'set readonly' })
vim.api.nvim_create_autocmd('BufRead', { pattern = '*.pacnew', command = 'set readonly' })
-- leave paste mode when leaving insert mode (if it was on)
vim.api.nvim_create_autocmd('InsertLeave', { pattern = '*', command = 'set nopaste' })
-- help filetype detection (add as needed)
--vim.api.nvim_create_autocmd('BufRead', { pattern = '*.ext', command = 'set filetype=someft' })
-- Ansible playbooks and roles are YAML, so nvim calls them yaml and ansiblels never
-- attaches while yamlls complains about schemas it cannot resolve. Match on the layout
-- ansible itself imposes (roles/<name>/tasks, group_vars, host_vars, an ansible/ dir) and
-- leave everything else as plain yaml.
-- nvim does not know .j2 at all, so templates open with no filetype and therefore no
-- syntax and no treesitter. nvim-treesitter ships a jinja parser, so naming the filetype
-- is the whole fix. The base language underneath varies (openssl conf, systemd units) and
-- goes unhighlighted, but the Jinja layer is the part worth seeing.
vim.filetype.add({
    extension = {
        j2 = 'jinja',
        jinja = 'jinja',
        jinja2 = 'jinja',
    },
})

vim.filetype.add({
    pattern = {
        ['.*/ansible/.*%.ya?ml'] = 'yaml.ansible',
        ['.*/roles/.*/tasks/.*%.ya?ml'] = 'yaml.ansible',
        ['.*/roles/.*/handlers/.*%.ya?ml'] = 'yaml.ansible',
        ['.*/group_vars/.*%.ya?ml'] = 'yaml.ansible',
        ['.*/host_vars/.*%.ya?ml'] = 'yaml.ansible',
        ['.*/playbooks/.*%.ya?ml'] = 'yaml.ansible',
    },
})

-- correctly classify mutt buffers
local email = vim.api.nvim_create_augroup('email', { clear = true })
vim.api.nvim_create_autocmd({ 'BufNewFile', 'BufRead' }, {
    pattern = '/tmp/mutt*',
    group = email,
    command = 'setfiletype mail',
})
-- also, produce "flowed text" wrapping
-- https://brianbuccola.com/line-breaks-in-mutt-and-vim/
vim.api.nvim_create_autocmd('Filetype', {
  pattern = 'mail',
  group = email,
  command = 'setlocal formatoptions+=w',
})
-- shorter columns in text because it reads better that way
local text = vim.api.nvim_create_augroup('text', { clear = true })
for _, pat in ipairs({'text', 'markdown', 'mail', 'gitcommit'}) do
    vim.api.nvim_create_autocmd('Filetype', {
        pattern = pat,
        group = text,
        command = 'setlocal spell tw=72 colorcolumn=73',
    })
end
--- tex has so much syntax that a little wider is ok
vim.api.nvim_create_autocmd('Filetype', {
    pattern = 'tex',
    group = text,
    command = 'setlocal spell tw=80 colorcolumn=81',
})
-- TODO: no autocomplete in text

-------------------------------------------------------------------------------
--
-- plugin configuration
--
-------------------------------------------------------------------------------
-- first, grab the manager
-- https://github.com/folke/lazy.nvim
local lazypath = vim.fn.stdpath("data") .. "/lazy/lazy.nvim"
if not vim.loop.fs_stat(lazypath) then
    vim.fn.system({
        "git",
        "clone",
        "--filter=blob:none",
        "https://github.com/folke/lazy.nvim.git",
        "--branch=stable", -- latest stable release
        lazypath,
    })
end
vim.opt.rtp:prepend(lazypath)

-- still love habamax
local function habamax_setup()
    vim.cmd([[colorscheme habamax]])
    vim.cmd[[hi Normal guibg=NONE ctermbg=NONE]]
    -- vim.api.nvim_set_hl(0, "Normal", { bg = "NONE", ctermbg = "NONE" })
    -- Make comments more prominent -- they are important.
    -- local bools = vim.api.nvim_get_hl(0, { name = 'Boolean' })
    -- vim.api.nvim_set_hl(0, 'Comment', bools)

    -- Make it clearly visible which argument we're at.
    local marked = vim.api.nvim_get_hl(0, { name = 'PMenu' })
    vim.api.nvim_set_hl(0, 'LspSignatureActiveParameter', {
        fg = marked.fg,
        bg = marked.bg,
        ctermfg = marked.ctermfg,
        ctermbg = marked.ctermbg,
        bold = true
    })
end

habamax_setup()

-- then, setup!
require("lazy").setup({
    -- nice bar at the bottom
    {
        'itchyny/lightline.vim',
        lazy = false, -- also load at start since it's UI
        config = function()
            -- no need to also show mode in cmd line when we have bar
            vim.o.showmode = false
            vim.g.lightline = {
                active = {
                    left = {
                        { 'mode', 'paste' },
                        { 'readonly', 'filename', 'modified' }
                    },
                    right = {
                        { 'lineinfo' },
                        { 'percent' },
                        { 'fileencoding', 'filetype' }
                    },
                },
                component_function = {
                    filename = 'LightlineFilename'
                },
            }
            function LightlineFilenameInLua(opts)
                if vim.fn.expand('%:t') == '' then
                    return '[No Name]'
                else
                    return vim.fn.getreg('%')
                end
            end
            -- https://github.com/itchyny/lightline.vim/issues/657
            vim.api.nvim_exec(
                [[
                function! g:LightlineFilename()
                    return v:lua.LightlineFilenameInLua()
                endfunction
                ]],
                true
            )
        end
    },
    -- quick navigation
    {
        -- moved from github (ggandor/leap.nvim) to codeberg
        url = 'https://codeberg.org/andyg/leap.nvim',
        config = function()
            -- "Sneak-style" mappings (the successor to the deprecated
            -- create_default_mappings): s forward, S backward. See :help leap-mappings
            vim.keymap.set({ 'n', 'x', 'o' }, 's', '<Plug>(leap-forward)')
            vim.keymap.set({ 'n', 'x', 'o' }, 'S', '<Plug>(leap-backward)')
            vim.keymap.set('n', 'gs', '<Plug>(leap-from-window)')
        end
    },
    -- better %
    {
        'andymass/vim-matchup',
        config = function()
            vim.g.matchup_matchparen_offscreen = { method = "popup" }
        end
    },
    -- auto-cd to root of git project
    -- 'airblade/vim-rooter'
    {
        'notjedi/nvim-rooter.lua',
        config = function()
            require('nvim-rooter').setup()
        end
    },
    -- file tree, for getting the shape of a repo you do not know by heart. Toggled, never
    -- opened on startup. No devicons dependency, so the glyphs stay ASCII and it does not
    -- need a nerd font.
    {
        'nvim-tree/nvim-tree.lua',
        cmd = { 'NvimTreeToggle', 'NvimTreeFindFile' },
        keys = {
            { '<leader>t', '<cmd>NvimTreeToggle<cr>', desc = 'toggle file tree' },
        },
        config = function()
            require('nvim-tree').setup({
                hijack_cursor = true,
                view = { width = 34 },
                renderer = {
                    icons = {
                        show = { file = false, folder = false, git = false },
                        glyphs = {
                            folder = { arrow_closed = '>', arrow_open = 'v' },
                        },
                    },
                },
                -- filters.git_ignored defaults to true, so anything in .gitignore is
                -- already hidden and per-project junk belongs there rather than here.
                -- This list is only for what git cannot know about.
                -- Entries are Vim regexes matched against the basename and the
                -- cwd-relative path, so escape the dot ('.git' would swallow .gitignore)
                -- and anchor it (or it matches 'digit').
                filters = {
                    custom = { '^\\.git$', '^\\.DS_Store$' },
                },
            })
        end,
    },
    -- fzf support for ^p
    {
        'junegunn/fzf.vim',
        -- Let lazy clone the repo wherever it likes. All we need from it is
        -- plugin/fzf.vim on the runtimepath, and fzf#run resolves the binary through
        -- executable('fzf'), so whatever is on PATH gets used. No per-OS paths.
        dependencies = { 'junegunn/fzf' },
        config = function()
            vim.g.fzf_layout = { window = { width = 0.7, height = 0.4, xoffset = 0.5, yoffset = 0.5 } }
            vim.g.fzf_colors = {
                fg      = { 'fg', 'Normal' },
                bg      = { 'bg', 'Normal' },
                hl      = { 'fg', 'Comment' },
                ['fg+'] = { 'fg', 'Normal' },
                ['bg+'] = { 'bg', 'CursorLine' },
                ['hl+'] = { 'fg', 'Statement' },
                info    = { 'fg', 'PreProc' },
                border  = { 'fg', 'Comment' },
                prompt  = { 'fg', 'Conditional' },
                pointer = { 'fg', 'Exception' },
                marker  = { 'fg', 'Keyword' },
                spinner = { 'fg', 'Label' },
                header  = { 'fg', 'Comment' },
            }
            vim.api.nvim_create_user_command('Rg', function(arg)
                local fmt = 'rg --column --line-number --no-heading --color=always --smart-case -- %s || true'
                local spec = vim.fn['fzf#vim#with_preview']({
                    options = {
                        '--phony', '--query', arg.args,
                        '--bind', 'change:reload:' .. string.format(fmt, '{q}'),
                    },
                })
                vim.fn['fzf#vim#grep'](string.format(fmt, vim.fn.shellescape(arg.args)), 1, spec, arg.bang)
            end, { bang = true, nargs = '*' })
            vim.keymap.set('n', '<leader>s', '<cmd>Rg<cr>')
        end
    },
    -- LSP
    {
        'neovim/nvim-lspconfig',
        -- cmp-nvim-lsp has to load with the LSP config, not behind cmp's InsertEnter
        -- trigger: by the time you enter insert mode the servers have already started
        -- and sent their capabilities.
        dependencies = { 'hrsh7th/cmp-nvim-lsp' },
        config = function()
            -- nvim 0.11+ native LSP: vim.lsp.config() sets per-server config,
            -- vim.lsp.enable() turns servers on. nvim-lspconfig now just ships
            -- the default configs (cmd/filetypes/root_markers) in its lsp/ dir.

            -- Tell every server what cmp can actually do. Without this they only see
            -- nvim's built-in capabilities, so servers that advertise
            -- completion.resolveProvider (ansiblels does) never get asked to resolve
            -- documentation for the highlighted item.
            vim.lsp.config('*', {
                capabilities = require('cmp_nvim_lsp').default_capabilities(),
            })

            -- Rust: override the defaults with our settings.
            vim.lsp.config('rust_analyzer', {
                settings = {
                    ["rust-analyzer"] = {
                        cargo = {
                            allFeatures = true,
                        },
                        imports = {
                            group = {
                                enable = false,
                            },
                        },
                        completion = {
                            postfix = {
                                enable = false,
                            },
                        },
                    },
                },
            })

            -- Zig and Go run on the shipped defaults.
            vim.lsp.enable({ 'rust_analyzer', 'zls', 'gopls' })

            -- Bash LSP (only if the server is installed)
            if vim.fn.executable('bash-language-server') == 1 then
                vim.lsp.config('bash_lsp', {
                    cmd = { 'bash-language-server', 'start' },
                    filetypes = { 'sh' },
                    root_markers = { '.git' },
                })
                vim.lsp.enable('bash_lsp')
            end

            -- Terraform. terraform-ls only gives you `terraform validate`, which catches
            -- syntax and type errors and nothing else. tflint runs as a second language
            -- server on the same buffer for the actual lint rules (unpinned providers,
            -- unused declarations, deprecated syntax). Diagnostics from both merge.
            if vim.fn.executable('terraform-ls') == 1 then
                vim.lsp.enable('terraformls')
            end
            if vim.fn.executable('tflint') == 1 then
                vim.lsp.enable('tflint')
            end

            -- Ansible. The server shells out to ansible and ansible-lint and reports the
            -- lint results as diagnostics, so both need to be on PATH to get anything
            -- beyond syntax. It only attaches to the yaml.ansible filetype, set below.
            if vim.fn.executable('ansible-language-server') == 1 then
                vim.lsp.enable('ansiblels')
            end

            -- Global mappings.
            -- See `:help vim.diagnostic.*` for documentation on any of the below functions
            vim.keymap.set('n', '<leader>e', vim.diagnostic.open_float)
            vim.keymap.set('n', '[d', vim.diagnostic.goto_prev)
            vim.keymap.set('n', ']d', vim.diagnostic.goto_next)
            vim.keymap.set('n', '<leader>q', vim.diagnostic.setloclist)

            -- Use LspAttach autocommand to only map the following keys
            -- after the language server attaches to the current buffer
            vim.api.nvim_create_autocmd('LspAttach', {
                group = vim.api.nvim_create_augroup('UserLspConfig', {}),
                callback = function(ev)
                    -- Enable completion triggered by <c-x><c-o>
                    vim.bo[ev.buf].omnifunc = 'v:lua.vim.lsp.omnifunc'

                    -- Buffer local mappings.
                    -- See `:help vim.lsp.*` for documentation on any of the below functions
                    local opts = { buffer = ev.buf }
                    vim.keymap.set('n', 'gD', vim.lsp.buf.declaration, opts)
                    vim.keymap.set('n', 'gd', vim.lsp.buf.definition, opts)
                    vim.keymap.set('n', 'K', vim.lsp.buf.hover, opts)
                    vim.keymap.set('n', 'gi', vim.lsp.buf.implementation, opts)
                    vim.keymap.set('n', '<leader>k', vim.lsp.buf.signature_help, opts)
                    vim.keymap.set('n', '<leader>wa', vim.lsp.buf.add_workspace_folder, opts)
                    vim.keymap.set('n', '<leader>wr', vim.lsp.buf.remove_workspace_folder, opts)
                    vim.keymap.set('n', '<leader>wl', function()
                        print(vim.inspect(vim.lsp.buf.list_workspace_folders()))
                    end, opts)
                    --vim.keymap.set('n', '<space>D', vim.lsp.buf.type_definition, opts)
                    vim.keymap.set('n', '<leader>r', vim.lsp.buf.rename, opts)
                    vim.keymap.set({ 'n', 'v' }, '<leader>a', vim.lsp.buf.code_action, opts)
                    vim.keymap.set('n', 'gr', vim.lsp.buf.references, opts)
                    -- <leader>f is a global mapping now (see conform.nvim below),
                    -- so it also works in buffers without an LSP (e.g. markdown).

                    local client = vim.lsp.get_client_by_id(ev.data.client_id)

                    -- When https://neovim.io/doc/user/lsp.html#lsp-inlay_hint stabilizes
                    -- *and* there's some way to make it only apply to the current line.
                    -- if client.server_capabilities.inlayHintProvider then
                    --     vim.lsp.inlay_hint(ev.buf, true)
                    -- end

                    -- None of this semantics tokens business.
                    -- https://www.reddit.com/r/neovim/comments/143efmd/is_it_possible_to_disable_treesitter_completely/
                    client.server_capabilities.semanticTokensProvider = nil
                end,
            })
        end
    },
    -- formatting: one <leader>f for everything, right tool per filetype
    {
        'stevearc/conform.nvim',
        event = { "BufWritePre" },
        cmd = { "ConformInfo" },
        config = function()
            require('conform').setup({
                formatters_by_ft = {
                    -- LSP handles Go/Rust/Zig; conform owns the rest.
                    markdown = { 'prettier' },
                    json = { 'prettier' },
                    yaml = { 'prettier' },
                },
            })
            -- format buffer; use a configured formatter if there is one,
            -- otherwise fall back to the LSP (so Go still uses gopls).
            vim.keymap.set({ 'n', 'v' }, '<leader>f', function()
                require('conform').format({ async = true, lsp_format = 'fallback' })
            end)
        end
    },
    -- LSP-based code-completion
    {
        "hrsh7th/nvim-cmp",
        -- load cmp on InsertEnter
        event = "InsertEnter",
        -- these dependencies will only be loaded when cmp loads
        -- dependencies are always lazy-loaded unless specified otherwise
        dependencies = {
            'neovim/nvim-lspconfig',
            "hrsh7th/cmp-nvim-lsp",
            "hrsh7th/cmp-buffer",
            "hrsh7th/cmp-path",
        },
        config = function()
            local cmp = require'cmp'
            -- show the menu even for one match, and never auto-select for me
            vim.opt.completeopt = 'menu,menuone,noselect'
            cmp.setup({
                snippet = {
                    -- neovim 0.10+ has native snippets, so no vsnip (or any
                    -- snippet plugin) needed. cmp still requires an expander.
                    expand = function(args)
                        vim.snippet.expand(args.body)
                    end,
                },
                mapping = cmp.mapping.preset.insert({
                    ['<C-b>'] = cmp.mapping.scroll_docs(-4),
                    ['<C-f>'] = cmp.mapping.scroll_docs(4),
                    ['<C-Space>'] = cmp.mapping.complete(),
                    ['<C-e>'] = cmp.mapping.abort(),
                    -- Accept currently selected item.
                    -- Set `select` to `false` to only confirm explicitly selected items.
                    ['<CR>'] = cmp.mapping.confirm({ select = true }),
                    -- Tab / Shift-Tab walk the completion menu
                    ['<Tab>'] = cmp.mapping(function(fallback)
                        if cmp.visible() then
                            cmp.select_next_item()
                        else
                            fallback()
                        end
                    end, { 'i', 's' }),
                    ['<S-Tab>'] = cmp.mapping(function(fallback)
                        if cmp.visible() then
                            cmp.select_prev_item()
                        else
                            fallback()
                        end
                    end, { 'i', 's' }),
                }),
                sources = cmp.config.sources({
                    { name = 'nvim_lsp' },
                }, {
                    { name = 'path' },
                    { name = 'buffer' },
                }),
                -- manual completion only: the menu never pops on its own.
                -- open it with <C-Space>; <Tab>/<S-Tab> move, <CR> confirms.
                -- overridden per filetype below where typing-to-complete earns its keep.
                completion = {
                    autocomplete = false,
                },
                experimental = {
                    ghost_text = true,
                },
            })

            -- Ansible and terraform are the two places where you are writing against a
            -- large vocabulary you do not have memorized (module names, resource
            -- attributes), so let the menu come to you here. Everything else stays on
            -- <C-Space>.
            cmp.setup.filetype({ 'yaml.ansible', 'terraform' }, {
                completion = { autocomplete = { 'TextChanged' } },
            })

            -- Enable completing paths in :
            cmp.setup.cmdline(':', {
                sources = cmp.config.sources({
                    { name = 'path' }
                })
            })
        end
    },
    -- auto-close brackets, quotes, and friends
    {
        'windwp/nvim-autopairs',
        event = "InsertEnter",
        dependencies = { "hrsh7th/nvim-cmp" },
        config = function()
            require('nvim-autopairs').setup({})
            -- when you pick a function from the completion menu, add the ()
            local ok, cmp_autopairs = pcall(require, 'nvim-autopairs.completion.cmp')
            if ok then
                require('cmp').event:on('confirm_done', cmp_autopairs.on_confirm_done())
            end
        end
    },
    -- inline function signatures
    {
        "ray-x/lsp_signature.nvim",
        event = "VeryLazy",
        opts = {},
        config = function(_, opts)
            -- Get signatures (and _only_ signatures) when in argument lists.
            require "lsp_signature".setup({
                doc_lines = 0,
                handler_opts = {
                    border = "none"
                },
            })
        end
    },
    -- language support
    -- terraform
    {
        'hashivim/vim-terraform',
        ft = { "terraform" },
        init = function()
            vim.g.terraform_fmt_on_save = 1
        end,
    },
    -- treesitter parsers. yaml.nvim depends on this too but never set it up, so nothing
    -- was being managed. Pinned to master: the main branch is a rewrite needing nvim
    -- 0.12+ (it calls vim.list.unique), and master is the branch upstream keeps around
    -- for 0.11. Revisit if this machine ever moves to 0.12.
    {
        'nvim-treesitter/nvim-treesitter',
        branch = 'master',
        build = ':TSUpdate',
        config = function()
            -- yaml.ansible is a compound filetype with no parser of its own.
            vim.treesitter.language.register('yaml', 'yaml.ansible')

            require('nvim-treesitter.configs').setup({
                -- Anything not listed below installs itself the first time a buffer of
                -- that filetype is opened, so this is not a list to keep up to date.
                auto_install = true,
                -- Preinstalled so a cold clone is usable offline and the first open of a
                -- common filetype does not block on a compile.
                ensure_installed = {
                    'bash', 'c', 'go', 'hcl', 'lua', 'markdown', 'rust',
                    'terraform', 'toml', 'yaml', 'zig',
                    'query', 'vim', 'vimdoc',
                },
                highlight = { enable = true },
                indent = { enable = true },
            })
        end,
    },
    -- svelte
    {
        'evanleck/vim-svelte',
        ft = { "svelte" },
    },
    -- toml
    'cespare/vim-toml',
    -- yaml
    {
        "cuducos/yaml.nvim",
        ft = { "yaml" },
        dependencies = {
            "nvim-treesitter/nvim-treesitter",
        },
    },
    -- rust
    {
        'rust-lang/rust.vim',
        ft = { "rust" },
        config = function()
            vim.g.rustfmt_autosave = 1
            vim.g.rustfmt_emit_files = 1
            vim.g.rustfmt_fail_silently = 0
            vim.g.rust_clip_command = 'wl-copy'
        end
    },
    -- zig
    {
        'ziglang/zig.vim',
        ft = { "zig" },
        config = function()
        end
    },
    {
        'fatih/vim-go',
        ft = { "go" },
        -- set in `init` (runs before the plugin loads) so vim-go doesn't wire
        -- its own buffer mappings. let gopls/LSP own gd, K, and completion;
        -- vim-go otherwise hijacks them in Go buffers and fights the LSP.
        init = function()
            vim.g.go_def_mapping_enabled = 0
            vim.g.go_doc_keywordprg_enabled = 0
            vim.g.go_code_completion_enabled = 0
        end,
        config = function()
            vim.g.go_fmt_command = "goimports"
            vim.g.go_auto_type_info = 1
        end
    },
    -- fish
    'khaveesh/vim-fish-syntax',
    -- markdown
    {
        'plasticboy/vim-markdown',
        ft = { "markdown" },
        dependencies = {
            'godlygeek/tabular',
        },
        config = function()
            -- never ever fold!
            vim.g.vim_markdown_folding_disabled = 1
            -- support front-matter in .md files
            vim.g.vim_markdown_frontmatter = 1
            -- 'o' on a list item should insert at same level
            vim.g.vim_markdown_new_list_item_indent = 0
            -- don't add bullets when wrapping:
            -- https://github.com/preservim/vim-markdown/issues/232
            vim.g.vim_markdown_auto_insert_bullets = 0
        end
    },
})

--[[

leftover things from init.vim that i may still end up wanting

" Completion
" Better completion
" menuone: popup even when there's only one match
" noinsert: Do not insert text until a selection is made
" noselect: Do not select, force user to select one from the menu
set completeopt=menuone,noinsert,noselect

" Settings needed for .lvimrc
set exrc
set secure

" Wrapping options
set formatoptions=tc " wrap text and comments using textwidth
set formatoptions+=r " continue comments when pressing ENTER in I mode
set formatoptions+=q " enable formatting of comments with gq
set formatoptions+=n " detect lists for formatting
set formatoptions+=b " auto-wrap in insert mode, and do not wrap old long lines

" <leader>q shows stats
nnoremap <leader>q g<c-g>

--]]
