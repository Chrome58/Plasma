#===============================================================================
# assembler
#===============================================================================
import	project		# project variables
import	directives	# assembler directives
import	instructions	# instructions definitions
import	datas		# data structures
import	bios		# MSX BIOS dictionary
import	re		# Python regex library

#-------------------------------------------------------------------------------
# parse line
# label{:} [repeat] instruction operand
#-------------------------------------------------------------------------------
def parse(line):
	# remove comments and trailing whitespace
	line = line.split(';')[0].rstrip()

	# search for [repeat] followed by at least one whitespace, at the start of the line
	#	group 1: without a label
	#	group 2: after a label
	repeat = re.match(r'(\[[\x20-\x7E]+\])\s{1}|[.@]?[a-zA-Z]\w+:?\s+(\[[\x20-\x7E]+\])\s{1}',line)
	if repeat:
		repeat = repeat[1] or repeat[2]
		line = line.replace(repeat,'')
	else: repeat = 1

	# split line in 3 fields, by whitespace or tab
	field = re.split(r'\s+',line,2)

	# field 1:label
	try:
		if re.fullmatch(r'[.@]?[a-zA-Z]\w+:?',field[0]): yield field[0].replace(':','')
		elif not(field[0]): yield None		# no label
		else: yield '#'+field[0]		# illegal label
	except IndexError: yield None

	# field 2:repeat
	yield repeat

	# field 3:instruction
	try: yield field[1]
	except IndexError: yield None

	# field 4:operand
	try: yield field[2]
	except IndexError: yield None

#-------------------------------------------------------------------------------
# process label
#-------------------------------------------------------------------------------
def process_label(this_label,pass_number):
	reserved = ('macro','endmacro','if','elseif','else','endif')
	# illegal labels
	if this_label[0]=='#' or '_o_' in this_label: return 'error: illegal label: '+this_label
	if this_label in reserved: return 'error: illegal label: '+this_label
	
	# rank 0 label
	if this_label[0]=='@':
		this_label = this_label[1:]

	# rank 2 label
	elif this_label[0]=='.':
		project.label_tree[2] = this_label[1:]
		this_label = '_o_'.join(project.label_tree)
	
	# rank 1 label
	else:	
		project.label_tree[1]=this_label
		project.label_tree[2]=''
		this_label = '_o_'.join(project.label_tree)				
		
	if project.label_tree[0]=='': this_label=this_label[3:]
	if project.label_tree[2]=='': this_label=this_label[:-3]
	
	# duplicate labels (pass 2 only)
	if this_label in project.labels and pass_number==1:
		this_label = this_label.replace('_o_','.')
		return	'error: duplicate label: '+this_label

	# orphan labels
	elif this_label.startswith('_o_'):
		this_label = this_label.replace('_o_','.')	
		return 'error: orphan local label: '+this_label
			
	else:
		project.labels[this_label] = project.address

#-------------------------------------------------------------------------------
# append log
# line:address	code  statement
#-------------------------------------------------------------------------------
def add2log(code,line):
	line_address='{:6d}:{:0>4X}  '.format(project.counter,project.address)
	if code:
		if len(code)<=8:
			byte_string =' '.join('{:0>2X}'.format(byte) for byte in code)
			project.log+=line_address+'{:<24}\t'.format(byte_string)+line
		else:
			add2log(code[:8],line)
			code = code[8:]
			while len(code)>8:
				add2log(code[:8],'\n')
				code = code[8:]
			add2log(code,'\n')
	else:
		project.log+=line_address+'\t\t\t\t'+line

#-------------------------------------------------------------------------------
# first pass
#-------------------------------------------------------------------------------	
def pass1():
	macro_block = False
	if_block = False
	macro = []

	for statement in project.source:
		code,message = None,''			# reset code list and message string
		project.counter+=1			# line = line+1

		# end of assembly
		#-------------------------------------------------------------------------------
		if statement.strip()=='end': break

		# lines to skip
		#-------------------------------------------------------------------------------
		if statement.isspace() or statement.startswith(';'): continue	# empty/comment lines
		if '/*' in statement: project.comment_block = True		# comment blocks start
		if project.comment_block and '*/' in statement:
			project.comment_block = False				# comment blocks end
			continue

		# conditional assembly
		#-------------------------------------------------------------------------------
		if statement.startswith(('if ','if\t')):
			if_block = True
			condition = eval(statement[3:].strip(),{},project.labels)
			continue
		if if_block:
			if not condition and statement.startswith(('elseif ','elseif\t')):
				condition = eval(statement[7:].strip(),{},project.labels)
				continue
			if statement.rstrip()=='else':
				condition = True
				continue
			if statement.rstrip()=='endif':
				if_block = False
				continue
			elif not condition: continue

		# macros
		#-------------------------------------------------------------------------------
		if statement.startswith(('macro ','macro\t')):
			macro_block = True
			macro = [statement[6:].strip()]
			continue
		if macro_block:
			if statement.rstrip()=='endmacro':
				macro_block=False
				project.macros[macro[0]]=macro[1:]
				continue
			else:
				macro.append(statement)
				continue

		# parse line
		#-------------------------------------------------------------------------------
		label,repeat,inst,operand = tuple(parse(statement))

		# label
		#-------------------------------------------------------------------------------
		if label: message = process_label(label,1)

		# directives, instructions, macros, data structures
		#-------------------------------------------------------------------------------
		if inst:
			if   inst in directives.table:	 code,message = None,directives.table[inst](operand)
			elif inst in instructions.table: code,message = instructions.table[inst].code(operand)
			elif inst in datas.table:        code,message = datas.table[inst](operand)
			elif inst in project.macros:     project.source[project.counter:project.counter] = ['# expanding macro: '+inst+'\n']+project.macros[inst]+['# end of macro\n']
			else: 				 code,message = None,'error: unknown instruction: '+inst

			# code
			if code and repeat is str: code*=eval(repeat[1:-1],{},project.labels) # /!\ temporaire /!\

		# code output
		#-------------------------------------------------------------------------------
		if code: project.address+=len(code)

#-------------------------------------------------------------------------------
# second pass
#-------------------------------------------------------------------------------		
def pass2():
	# reset some project variables
	#-------------------------------------------------------------------------------
	project.address = 0	# address counter
	project.counter = 0	# line counter
	macro_block = False
	if_block = False

	for statement in project.source:
		code,message = None,''			# reset code list and message string
		project.counter+=1			# line = line+1

		# end of assembly
		#-------------------------------------------------------------------------------
		if statement.strip()=='end':
			add2log(None,statement)
			break

		# lines to skip
		#-------------------------------------------------------------------------------
		if statement.isspace() or statement.startswith(';'):		# empty/comment lines
			add2log(None,statement)
			continue
		if statement.startswith('# '):					# assembler messages
			project.log+=statement
			#project.counter-=1 --> fait planter le programme à cause de include
			continue
		if '/*' in statement: project.comment_block = True		# comment blocks start
		if project.comment_block:
			add2log(None,statement)
			if '*/' in statement: project.comment_block = False	# comment blocks end
			continue

		# conditional assembly
		#-------------------------------------------------------------------------------
		if statement.startswith(('if ','if\t')):
			if_block = True
			condition = eval(statement[3:].strip(),{},project.labels)
			add2log(None,statement)
			continue
		if if_block:
			if not condition and statement.startswith(('elseif ','elseif\t')):
				condition = eval(statement[7:].strip(),{},project.labels)
				add2log(None,statement)
				continue
			if statement.rstrip()=='else':
				condition = True
				add2log(None,statement)
				continue
			if statement.rstrip()=='endif':
				if_block = False
				add2log(None,statement)
				continue
			elif not condition:
				add2log(None,'~'+statement)
				continue

		# macros
		#-------------------------------------------------------------------------------
		if statement.startswith(('macro ','macro\t')):
			macro_block = True
			macro = [statement[6:].strip()]
			add2log(None,statement)
			continue
		if macro_block:
			if statement.rstrip()=='endmacro':
				macro_block=False
				project.macros[macro[0]]=macro[1:]
				add2log(None,statement)
				continue
			else:
				macro.append(statement)
				add2log(None,'< '+statement)
				continue

		# parse line
		#-------------------------------------------------------------------------------
		label,repeat,inst,operand = tuple(parse(statement))

		# label
		#-------------------------------------------------------------------------------
		if label:
			message = process_label(label,2)
			if message:
				project.log += 'line '+str(project.counter)+' - '+message+'\n'
				project.msg += 'line '+str(project.counter)+' - '+message+'\n'

		# directives, instructions, macros, data structures
		#-------------------------------------------------------------------------------
		if inst:
			if   inst in directives.table:	 code,message = None,directives.table[inst](operand)
			elif inst in instructions.table: code,message = instructions.table[inst].code(operand)
			elif inst in datas.table:        code,message = datas.table[inst](operand)
			elif inst in project.macros:     project.source[project.counter:project.counter] = ['# expanding macro: '+inst+'\n']+project.macros[inst]+['# end of macro\n']
			else: 				 code,message = None,'error: unknown instruction: '+inst

			# message
			if message:
				project.log += 'line '+str(project.counter)+' - '+message+'\n'
				project.msg += 'line '+str(project.counter)+' - '+message+'\n'

			# code
			if code and repeat is str: code*=eval(repeat[1:-1],{},project.labels) # /!\ temporaire /!\

		# log output
		#-------------------------------------------------------------------------------
		add2log(code,statement)

		# bin output
		#-------------------------------------------------------------------------------
		if code:
			#project.bin.extend(code)
			#project.address+=len(code)
			#if project.address>65535:
			project.bin[project.address:project.address+len(code)]=code
			project.address+=len(code)
